"""
Pipeline: ядро системы обработки заявок с RAG и YandexGPT.
Поддерживает 4 режима поиска: simple, hybrid, rerank, hybrid_rerank.
Интегрирован с YandexGPT для извлечения структурированных данных.
Автоматически загружает .env из корня проекта.
"""

import os
import re
import json
import logging
from typing import Dict, Any, Optional
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator
from app.knowledge_base import KnowledgeBase


# Загружаем .env из корня проекта
_project_root = Path(__file__).parent.parent
load_dotenv(_project_root / ".env")


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# === Pydantic-модель ===

class Order(BaseModel):
    """Модель заявки с валидацией."""
    
    client_name: Optional[str] = Field(None, description="Название компании или имя клиента")
    product: Optional[str] = Field(None, description="Название продукта")
    quantity: Optional[int] = Field(None, ge=1, le=10000, description="Количество")
    phone: Optional[str] = Field(None, description="Телефон")
    email: Optional[str] = Field(None, description="Email")
    comment: Optional[str] = Field(None, description="Комментарий")
    
    @field_validator("product", mode="before")
    @classmethod
    def clean_product(cls, v):
        if v is None:
            return None
        v = str(v).strip()
        return v if len(v) >= 2 else None
    
    @field_validator("client_name", mode="before")
    @classmethod
    def clean_client_name(cls, v):
        if v is None:
            return None
        v = str(v).strip()
        return v if len(v) >= 2 else None


# === Промпт ===

RAG_PROMPT = """Ты — система извлечения структурированных данных из заявок.

=== БАЗА ЗНАНИЙ КЛИЕНТА ===
{context}

=== ЗАДАЧА ===
Извлеки из заявки данные по схеме:
- client_name: str (название компании или имя, если есть)
- product: str (название продукта)
- quantity: int (количество, от 1 до 10000)
- phone: str (телефон, если есть)
- email: str (email, если есть)
- comment: str (комментарий/детали, если есть)

=== ПРАВИЛА ===
1. Используй информацию из БЗ для уточнения названий продуктов
2. Если данных нет — верни null для этого поля
3. Верни ТОЛЬКО валидный JSON, БЕЗ markdown-кодблоков, БЕЗ комментариев

=== ЗАЯВКА ===
{raw_text}

=== ФОРМАТ ОТВЕТА (строго JSON, без ``` ) ===
{{"client_name": "...", "product": "...", "quantity": ..., "phone": "...", "email": "...", "comment": "..."}}
"""


def clean_llm_response(response: str) -> str:
    """
    Очищает ответ LLM от markdown-кодблоков и лишнего текста.
    Извлекает первый валидный JSON из ответа.
    """
    # 1. Убираем markdown-кодблоки ```json ... ``` или ``` ... ```
    pattern = r"```(?:json)?\s*(\{.*?\})\s*```"
    match = re.search(pattern, response, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # 2. Ищем первый JSON-объект в тексте
    pattern2 = r"\{[^{}]*\}"
    match2 = re.search(pattern2, response, re.DOTALL)
    if match2:
        return match2.group(0).strip()
    
    # 3. Если ничего не нашли — возвращаем как есть
    return response.strip()


class Pipeline:
    """Пайплайн с настраиваемым режимом поиска и YandexGPT."""

    def __init__(
        self,
        client_id: str = "client_1",
        kb_directory: str = "knowledge_base/chroma_db",
        llm_client=None,
        search_mode: str = "hybrid_rerank"
    ):
        self.client_id = client_id
        self.llm_client = llm_client
        self.search_mode = search_mode
        
        self.kb = KnowledgeBase(persist_directory=kb_directory)
        
        logger.info(f"🔧 Pipeline инициализирован")
        logger.info(f"   Клиент: {client_id}")
        logger.info(f"   Режим поиска: {search_mode}")
        logger.info(f"   Документов в БЗ: {self.kb.collection.count()}")

    def _search_context(self, query: str, n_results: int = 3) -> str:
        """Ищет контекст в БЗ в выбранном режиме."""
        docs = self.kb.smart_search(
            query=query,
            n_results=n_results,
            client_id=self.client_id,
            mode=self.search_mode
        )
        
        if not docs:
            logger.warning("⚠️ Не найдено документов в БЗ")
            return "База знаний пуста."
        
        # Формируем контекст
        context_parts = []
        for doc in docs:
            source = doc["metadata"].get("source", "unknown")
            category = doc["metadata"].get("category", "unknown")
            text = doc["text"][:500]
            
            score_info = ""
            if "rerank_score" in doc:
                score_info = f" [rerank: {doc['rerank_score']:.3f}]"
            
            context_parts.append(
                f"[{source}] (категория: {category}){score_info}:\n{text}"
            )
        
        context = "\n\n---\n\n".join(context_parts)
        
        logger.info(f"📚 Контекст: {len(docs)} документов, {len(context)} символов")
        return context

    def _call_llm(self, prompt: str, max_retries: int = 2) -> str:
        """
        Вызывает LLM с retry при сетевых ошибках.
        """
        if not self.llm_client:
            from app.llm_client import create_llm_client
            self.llm_client = create_llm_client(provider="yandex")
        
        system_prompt = (
            "Ты — система извлечения структурированных данных из заявок. "
            "Отвечай ТОЛЬКО валидным JSON, без markdown-кодблоков (```), "
            "без комментариев и пояснений. "
            "Если данных нет — используй null."
        )
        
        last_error = None
        for attempt in range(1, max_retries + 1):
            try:
                result = self.llm_client.generate(
                    prompt=prompt,
                    system_prompt=system_prompt,
                    temperature=0.2,
                    max_tokens=500
                )
                return result
            except Exception as e:
                last_error = e
                if attempt < max_retries:
                    logger.warning(f"⚠️ Попытка {attempt}/{max_retries} не удалась: {e}. Повтор через 2 сек...")
                    import time
                    time.sleep(2)
                else:
                    logger.error(f"❌ Все {max_retries} попыток не удались")
        
        raise last_error

    def process(self, raw_text: str) -> Dict[str, Any]:
        """Обрабатывает заявку: RAG → LLM → очистка → Pydantic."""
        logger.info(f"📨 Заявка: {raw_text[:50]}...")
        
        # 1. Поиск контекста в БЗ
        context = self._search_context(raw_text)
        
        # 2. Формирование промпта
        prompt = RAG_PROMPT.format(context=context, raw_text=raw_text)
        
        # 3. Вызов LLM (с retry)
        llm_response = self._call_llm(prompt)
        
        # 4. Очистка ответа от markdown-кодблоков
        cleaned_response = clean_llm_response(llm_response)
        
        # 5. Парсинг JSON
        try:
            data = json.loads(cleaned_response)
        except json.JSONDecodeError as e:
            logger.error(f"❌ Ошибка парсинга JSON: {e}")
            logger.error(f"   Сырой ответ: {llm_response[:200]}")
            logger.error(f"   Очищенный: {cleaned_response[:200]}")
            data = {}
        
        # 6. Валидация через Pydantic
        try:
            order = Order(**data)
            result = order.model_dump()
            status = "valid"
        except Exception as e:
            logger.error(f"❌ Ошибка валидации: {e}")
            result = data
            status = "invalid"
        
        return {
            "status": status,
            "data": result,
            "context_used": bool(context and context != "База знаний пуста."),
            "search_mode": self.search_mode,
            "raw_llm_response": llm_response,
            "cleaned_response": cleaned_response
        }


def main():
    """Демонстрация работы пайплайна с YandexGPT."""
    print("🧪 Демонстрация Pipeline с YandexGPT")
    print("=" * 70)
    
    query = "Здравствуйте! Мы компания ООО Ромашка, хотим заказать стол для переговорной на 12 человек. Телефон +79991234567"
    
    print(f"\n📨 Заявка: {query}")
    
    pipeline = Pipeline(
        client_id="client_1",
        search_mode="hybrid_rerank"
    )
    
    result = pipeline.process(query)
    
    print(f"\n{'='*70}")
    print(f"📊 РЕЗУЛЬТАТ")
    print(f"{'='*70}")
    print(f"✅ Статус: {result['status']}")
    print(f"🔍 Режим поиска: {result['search_mode']}")
    print(f"📚 Контекст использован: {result['context_used']}")
    
    print(f"\n📊 Извлечённые данные:")
    for key, value in result["data"].items():
        if value:
            print(f"   {key}: {value}")
    
    print(f"\n🤖 Сырой ответ LLM:")
    print(f"   {result['raw_llm_response'][:300]}")
    
    print(f"\n🧹 Очищенный ответ:")
    print(f"   {result['cleaned_response'][:300]}")


if __name__ == "__main__":
    main()