"""
Скрипт для загрузки документов клиентов в базу знаний.
Запуск: python scripts/ingest_documents.py
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from app.knowledge_base import KnowledgeBase


def main():
    print("🚀 Загрузка документов в базу знаний...")
    
    kb = KnowledgeBase()
    
    # Загружаем документы для клиента 1
    count = kb.add_documents_from_folder(
        folder_path="knowledge_base/documents/client_1",
        client_id="client_1"
    )
    
    print(f"\n✅ Загружено {count} документов")
    print(f"📊 Статистика БЗ: {kb.get_stats()}")


if __name__ == "__main__":
    main()