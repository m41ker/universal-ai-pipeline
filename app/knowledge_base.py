"""
Knowledge Base: векторная база знаний клиентов для RAG.
Поддерживает 4 режима поиска:
  1. Simple — обычный векторный поиск
  2. Hybrid — гибридный поиск по категориям
  3. Rerank — обычный поиск + cross-encoder reranking
  4. Hybrid+Rerank — комбо (рекомендуется для production)

Reranker опционален: если sentence-transformers не установлен,
система автоматически использует hybrid search без reranking.

Совместимо с ChromaDB 1.x (использует $and для фильтров).
"""

import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
import chromadb


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class KnowledgeBase:
    """Векторная база знаний для RAG."""

    def __init__(
        self,
        persist_directory: str = "knowledge_base/chroma_db",
        collection_name: str = "client_knowledge"
    ):
        self.persist_directory = Path(persist_directory)
        self.persist_directory.parent.mkdir(parents=True, exist_ok=True)
        
        self.chroma_client = chromadb.PersistentClient(
            path=str(self.persist_directory)
        )
        
        self.collection = self.chroma_client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        
        # Кэш reranker (ленивая загрузка)
        self._reranker = None
        self._reranker_checked = False  # Флаг, что мы уже пытались загрузить
        
        logger.info(f"📚 Knowledge Base инициализирована")
        logger.info(f"   Папка БД: {self.persist_directory}")
        logger.info(f"   Документов в БД: {self.collection.count()}")

    # ========================================
    # ЗАГРУЗКА ДОКУМЕНТОВ
    # ========================================

    def add_document(
        self,
        text: str,
        metadata: Dict[str, Any],
        doc_id: Optional[str] = None
    ) -> str:
        """Добавляет один документ в БЗ."""
        if not doc_id:
            client_id = metadata.get("client_id", "unknown")
            source = metadata.get("source", "unknown")
            doc_id = f"{client_id}_{source}_{self.collection.count()}"
        
        self.collection.add(
            documents=[text],
            metadatas=[metadata],
            ids=[doc_id]
        )
        
        logger.info(f"📄 Добавлен документ: {doc_id} ({len(text)} символов)")
        return doc_id

    def add_documents_from_folder(
        self,
        folder_path: str,
        client_id: str,
        extensions: List[str] = None
    ) -> int:
        """Загружает все документы из папки в БЗ."""
        if extensions is None:
            extensions = [".md", ".txt"]
        
        folder = Path(folder_path)
        if not folder.exists():
            logger.warning(f"⚠️ Папка не найдена: {folder_path}")
            return 0
        
        count = 0
        for file_path in folder.iterdir():
            if file_path.is_file() and file_path.suffix.lower() in extensions:
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        text = f.read()
                    
                    category = self._detect_category(file_path.name)
                    
                    metadata = {
                        "client_id": client_id,
                        "source": file_path.name,
                        "file_path": str(file_path),
                        "category": category
                    }
                    
                    doc_id = f"{client_id}_{file_path.stem}"
                    self.add_document(text, metadata, doc_id)
                    count += 1
                    
                except Exception as e:
                    logger.error(f"❌ Ошибка загрузки {file_path}: {e}")
        
        logger.info(f"✅ Загружено {count} документов из {folder_path}")
        return count

    def _detect_category(self, filename: str) -> str:
        """Автоопределение категории по имени файла."""
        filename_lower = filename.lower()
        
        if "spec" in filename_lower or "tech" in filename_lower:
            return "specs"
        elif "faq" in filename_lower or "question" in filename_lower:
            return "faq"
        elif "catalog" in filename_lower or "product" in filename_lower:
            return "catalog"
        elif "price" in filename_lower or "cost" in filename_lower:
            return "price"
        else:
            return "other"

    # ========================================
    # ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ
    # ========================================

    def _build_where_filter(
        self,
        client_id: Optional[str] = None,
        category: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Строит where-фильтр для ChromaDB 1.x.
        Использует $and для нескольких условий.
        """
        conditions = []
        
        if client_id:
            conditions.append({"client_id": {"$eq": client_id}})
        
        if category:
            conditions.append({"category": {"$eq": category}})
        
        if len(conditions) == 0:
            return None
        elif len(conditions) == 1:
            return conditions[0]
        else:
            return {"$and": conditions}

    def _format_results(self, results) -> List[Dict[str, Any]]:
        """Форматирует результаты ChromaDB в единый формат."""
        documents = []
        if results and results["documents"]:
            for i, doc_text in enumerate(results["documents"][0]):
                documents.append({
                    "text": doc_text,
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else None,
                    "id": results["ids"][0][i] if results["ids"] else None
                })
        return documents

    # ========================================
    # ВАРИАНТ 1: ОБЫЧНЫЙ ПОИСК
    # ========================================

    def search(
        self,
        query: str,
        n_results: int = 3,
        client_id: Optional[str] = None,
        category: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        ВАРИАНТ 1: Обычный векторный поиск.
        Увеличивает n_results для большего контекста.
        """
        where = self._build_where_filter(client_id, category)
        
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where
        )
        
        documents = self._format_results(results)
        
        logger.info(f"🔍 [Simple] Найдено {len(documents)} документов")
        return documents

    # ========================================
    # ВАРИАНТ 2: ГИБРИДНЫЙ ПОИСК
    # ========================================

    def hybrid_search(
        self,
        query: str,
        n_results: int = 5,
        client_id: Optional[str] = None,
        categories: List[str] = None
    ) -> List[Dict[str, Any]]:
        """
        ВАРИАНТ 2: Гибридный поиск по категориям.
        Ищет в каждой категории отдельно, объединяет и сортирует.
        """
        if categories is None:
            categories = ["specs", "catalog", "price", "faq", "other"]
        
        all_results = []
        
        for category in categories:
            docs = self.search(
                query=query,
                n_results=2,
                client_id=client_id,
                category=category
            )
            all_results.extend(docs)
        
        # Сортируем по distance (меньше = лучше)
        all_results.sort(key=lambda x: x["distance"] if x["distance"] is not None else 1.0)
        
        # Убираем дубликаты по ID
        seen_ids = set()
        unique_results = []
        for doc in all_results:
            if doc["id"] not in seen_ids:
                seen_ids.add(doc["id"])
                unique_results.append(doc)
        
        top_results = unique_results[:n_results]
        
        logger.info(f"🔍 [Hybrid] {len(top_results)} из {len(all_results)} документов")
        return top_results

    # ========================================
    # ВАРИАНТ 3: RERANKING (ОПЦИОНАЛЬНО)
    # ========================================

    def _get_reranker(self):
        """
        Ленивая загрузка cross-encoder модели.
        Если sentence-transformers не установлен (например, в Docker),
        возвращает None — система работает без reranking.
        """
        # Если уже проверяли и не получилось — не пытаемся снова
        if self._reranker_checked and self._reranker is None:
            return None
    
        if self._reranker is None:
            try:
                from sentence_transformers import CrossEncoder
                self._reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
                self._reranker_checked = True
                logger.info("✅ Reranker загружен: cross-encoder/ms-marco-MiniLM-L-6-v2")
            except ImportError:
                self._reranker_checked = True
                logger.warning("⚠️ sentence-transformers не установлен — reranking отключён")
                return None
            except Exception as e:
                self._reranker_checked = True
                logger.error(f"❌ Не удалось загрузить reranker: {e}")
                return None
    
        return self._reranker

    def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 3
    ) -> List[Dict[str, Any]]:
        """
        ВАРИАНТ 3: Reranking через cross-encoder.
        Переупорядочивает результаты по семантической близости.
        
        Если reranker недоступен — возвращает документы в исходном порядке.
        """
        if not documents:
            return []
        
        reranker = self._get_reranker()
        if reranker is None:
            logger.warning("⚠️ Reranker недоступен, возвращаем исходный порядок")
            return documents[:top_k]
        
        # Формируем пары (query, document)
        pairs = [(query, doc["text"]) for doc in documents]
        
        # Получаем scores от cross-encoder
        scores = reranker.predict(pairs)
        
        # Добавляем scores к документам
        for doc, score in zip(documents, scores):
            doc["rerank_score"] = float(score)
        
        # Сортируем по rerank_score (больше = лучше)
        documents.sort(key=lambda x: x.get("rerank_score", 0), reverse=True)
        
        top_results = documents[:top_k]
        
        logger.info(f"🔍 [Rerank] топ-{top_k} из {len(documents)}")
        return top_results

    # ========================================
    # КОМБО: ГИБРИДНЫЙ + RERANKING
    # ========================================

    def hybrid_rerank_search(
        self,
        query: str,
        n_results: int = 5,
        client_id: Optional[str] = None,
        categories: List[str] = None,
        rerank_top_k: int = 3
    ) -> List[Dict[str, Any]]:
        """
        КОМБО: Гибридный поиск + Reranking.
        Сначала ищем в категориях, потом переупорядочиваем.
        
        Если reranker недоступен — работает как обычный hybrid search.
        """
        # Шаг 1: Гибридный поиск (берём больше кандидатов)
        candidates = self.hybrid_search(
            query=query,
            n_results=n_results * 2,
            client_id=client_id,
            categories=categories
        )
        
        # Шаг 2: Reranking (если доступен)
        reranker = self._get_reranker()
        if reranker is not None:
            top_results = self.rerank(
                query=query,
                documents=candidates,
                top_k=rerank_top_k
            )
        else:
            # Fallback: просто берём топ-n_results из hybrid
            top_results = candidates[:rerank_top_k]
            logger.info(f"🔍 [Hybrid fallback] {len(top_results)} документов (без reranking)")
        
        return top_results

    # ========================================
    # УНИВЕРСАЛЬНЫЙ МЕТОД
    # ========================================

    def smart_search(
        self,
        query: str,
        n_results: int = 3,
        client_id: Optional[str] = None,
        mode: str = "hybrid_rerank"
    ) -> List[Dict[str, Any]]:
        """
        Универсальный метод поиска с выбором режима.
        
        Args:
            mode: режим поиска
                - "simple": обычный поиск
                - "hybrid": гибридный поиск
                - "rerank": обычный + reranking (если доступен)
                - "hybrid_rerank": гибридный + reranking (рекомендуется)
        """
        if mode == "simple":
            return self.search(
                query=query, n_results=n_results, client_id=client_id
            )
        
        elif mode == "hybrid":
            return self.hybrid_search(
                query=query, n_results=n_results, client_id=client_id
            )
        
        elif mode == "rerank":
            docs = self.search(
                query=query, n_results=n_results * 2, client_id=client_id
            )
            return self.rerank(
                query=query, documents=docs, top_k=n_results
            )
        
        elif mode == "hybrid_rerank":
            return self.hybrid_rerank_search(
                query=query, n_results=n_results, client_id=client_id
            )
        
        else:
            raise ValueError(f"Неизвестный режим поиска: {mode}")

    # ========================================
    # СТАТИСТИКА И ОЧИСТКА
    # ========================================

    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику базы знаний."""
        reranker_available = self._get_reranker() is not None
        
        return {
            "total_documents": self.collection.count(),
            "persist_directory": str(self.persist_directory),
            "collection_name": self.collection.name,
            "reranker_available": reranker_available
        }

    def clear(self):
        """Очищает базу знаний."""
        self.chroma_client.delete_collection(self.collection.name)
        self.collection = self.chroma_client.create_collection(
            name=self.collection.name,
            metadata={"hnsw:space": "cosine"}
        )
        logger.info("🗑️ База знаний очищена")