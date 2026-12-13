import sqlite3
import json
import logging
from typing import List, Dict, Any
from datetime import datetime


class AgentMemory:
    """Долгосрочная память агента на основе SQLite."""

    def __init__(self, db_path: str = "agent_memory.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self._create_tables()
        logging.info(f"💾 База памяти инициализирована: {db_path}")

    def _create_tables(self):
        """Создает таблицы, если их ещё нет."""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                business_name TEXT,
                client_identifier TEXT,
                raw_data TEXT,
                validation_status TEXT
            )
        """)
        self.conn.commit()

    def save_lead(self, business_name: str, client_identifier: str, data: Dict[str, Any], validation_status: str):
        """Сохраняет заявку в память."""
        timestamp = datetime.now().isoformat()
        raw_data_json = json.dumps(data, ensure_ascii=False)
        
        self.cursor.execute("""
            INSERT INTO leads (timestamp, business_name, client_identifier, raw_data, validation_status)
            VALUES (?, ?, ?, ?, ?)
        """, (timestamp, business_name, client_identifier, raw_data_json, validation_status))
        
        self.conn.commit()
        logging.info(f"💾 Заявка сохранена в память: {client_identifier}")

    def get_client_history(self, business_name: str, client_identifier: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Ищет историю заявок клиента."""
        self.cursor.execute("""
            SELECT timestamp, raw_data, validation_status
            FROM leads
            WHERE business_name = ? AND client_identifier = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """, (business_name, client_identifier, limit))
        
        rows = self.cursor.fetchall()
        history = []
        for row in rows:
            history.append({
                "timestamp": row[0],
                "data": json.loads(row[1]),
                "validation_status": row[2]
            })
        
        logging.info(f"🔍 Найдено {len(history)} прошлых заявок для {client_identifier}")
        return history

    def generate_client_summary(self, business_name: str, client_identifier: str) -> str:
        """Генерирует краткую сводку о клиенте для промпта."""
        history = self.get_client_history(business_name, client_identifier, limit=10)
        
        if not history:
            return "Это новый клиент, предыдущих заявок не найдено."
        
        total_deals = len(history)
        approved_deals = sum(1 for h in history if h["validation_status"] == "approved")
        
        summary = f"Это постоянный клиент. Всего заявок: {total_deals}. Одобрено: {approved_deals}. "
        summary += f"Последняя заявка: {history[0]['timestamp'][:10]}."
        
        return summary

    def get_all_clients_stats(self, business_name: str) -> List[Dict[str, Any]]:
        """Возвращает статистику по всем клиентам: ID, кол-во заявок, одобрено, требует проверки."""
        self.cursor.execute("""
            SELECT client_identifier, 
                   COUNT(*) as total,
                   SUM(CASE WHEN validation_status = 'approved' THEN 1 ELSE 0 END) as approved,
                   SUM(CASE WHEN validation_status = 'requires_manual_review' THEN 1 ELSE 0 END) as needs_review
            FROM leads
            WHERE business_name = ?
            GROUP BY client_identifier
            ORDER BY total DESC
        """, (business_name,))
        
        stats = []
        for row in self.cursor.fetchall():
            stats.append({
                "client_id": row[0],
                "total_deals": row[1],
                "approved": row[2],
                "needs_review": row[3]
            })
        return stats

    def close(self):
        """Закрывает соединение с БД."""
        self.conn.close()