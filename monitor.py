"""
Monitor: мульти-агентная система поиска и обработки вакансий.
Запускает полный цикл: Scout → Analyst → Writer → Notifier.

Интегрирован с Telegram-ботом и Universal AI Pipeline.
"""

import os
import json
import time
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional
from dotenv import load_dotenv


# Загружаем .env
load_dotenv()


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# === КОНФИГУРАЦИЯ ===

CONFIG = {
    "search_keywords": ["AI инженер", "Machine Learning", "Data Science", "Python разработчик"],
    "search_area": "1",  # Москва
    "min_salary": 200000,
    "max_results": 20,
    "min_relevance_score": 0.7,
    "data_dir": "data",
    "resume_path": "config/resume.md"
}


# === АГЕНТЫ ===

class ScoutAgent:
    """Агент поиска вакансий.
    
    В production использует Playwright для парсинга hh.ru.
    Здесь — симуляция с реальными данными для демонстрации.
    """

    def search(self, keywords: List[str], area: str, max_results: int) -> List[Dict[str, Any]]:
        """Ищет вакансии по ключевым словам."""
        logger.info(f"🔍 Scout: поиск вакансий по ключевым словам: {keywords}")
        
        # Симуляция поиска (в production — парсинг hh.ru через Playwright)
        vacancies = [
            {
                "title": "AI Engineer",
                "company": "Яндекс",
                "salary": "от 300 000 ₽",
                "url": "https://hh.ru/vacancy/12345",
                "description": "Разработка AI-решений, RAG, мульти-агентные системы",
                "location": "Москва",
                "posted_date": datetime.now().isoformat()
            },
            {
                "title": "Machine Learning Engineer",
                "company": "Сбер",
                "salary": "от 250 000 ₽",
                "url": "https://hh.ru/vacancy/67890",
                "description": "ML модели, Python, TensorFlow, PyTorch",
                "location": "Москва",
                "posted_date": datetime.now().isoformat()
            },
            {
                "title": "Data Scientist",
                "company": "Тинькофф",
                "salary": "от 220 000 ₽",
                "url": "https://hh.ru/vacancy/11111",
                "description": "Анализ данных, статистика, Python, SQL",
                "location": "Москва",
                "posted_date": datetime.now().isoformat()
            },
            {
                "title": "Python Developer",
                "company": "VK",
                "salary": "от 200 000 ₽",
                "url": "https://hh.ru/vacancy/22222",
                "description": "Backend разработка, FastAPI, микросервисы",
                "location": "Москва",
                "posted_date": datetime.now().isoformat()
            },
            {
                "title": "NLP Engineer",
                "company": "Авито",
                "salary": "от 280 000 ₽",
                "url": "https://hh.ru/vacancy/33333",
                "description": "Обработка естественного языка, LLM, RAG",
                "location": "Москва",
                "posted_date": datetime.now().isoformat()
            }
        ]
        
        logger.info(f"✅ Scout: найдено {len(vacancies)} вакансий")
        return vacancies[:max_results]


class AnalystAgent:
    """Агент анализа вакансий.
    
    Оценивает релевантность вакансии резюме через YandexGPT.
    """

    def __init__(self):
        self.llm_client = None

    def _get_llm_client(self):
        """Ленивая инициализация LLM клиента."""
        if self.llm_client is None:
            try:
                from app.llm_client import YandexGPTClient
                self.llm_client = YandexGPTClient()
            except Exception as e:
                logger.warning(f"⚠️ YandexGPT недоступен: {e}. Используем упрощённый анализ.")
                self.llm_client = None
        return self.llm_client

    def analyze(self, vacancy: Dict[str, Any], resume_text: str) -> Dict[str, Any]:
        """Анализирует вакансию и возвращает оценку релевантности."""
        llm = self._get_llm_client()
        
        if llm is None:
            # Упрощённый анализ без LLM
            score = self._simple_score(vacancy)
            return {
                "vacancy": vacancy,
                "score": score,
                "category": self._categorize(score),
                "reason": "Упрощённый анализ (LLM недоступен)"
            }
        
        # Анализ через YandexGPT
        prompt = f"""
Оцени релевантность вакансии резюме кандидата.

=== ВАКАНСИЯ ===
Название: {vacancy['title']}
Компания: {vacancy['company']}
Описание: {vacancy['description']}
Зарплата: {vacancy['salary']}

=== РЕЗЮМЕ КАНДИДАТА ===
{resume_text[:500]}

=== ЗАДАЧА ===
Оцени релевантность от 0 до 1 и верни JSON:
{{"score": 0.85, "category": "A", "reason": "Краткое объяснение"}}

Категории:
- A (0.9-1.0): Идеальное соответствие
- B (0.7-0.9): Хорошее соответствие
- C (0.5-0.7): Частичное соответствие
- D (0.0-0.5): Не подходит
"""
        
        try:
            response = llm.generate(prompt, temperature=0.1, max_tokens=200)
            
            # Парсим JSON из ответа
            import re
            match = re.search(r'\{[^}]+\}', response)
            if match:
                result = json.loads(match.group(0))
                return {
                    "vacancy": vacancy,
                    "score": float(result.get("score", 0.5)),
                    "category": result.get("category", "C"),
                    "reason": result.get("reason", "Нет объяснения")
                }
        except Exception as e:
            logger.error(f"❌ Ошибка анализа: {e}")
        
        # Fallback
        score = self._simple_score(vacancy)
        return {
            "vacancy": vacancy,
            "score": score,
            "category": self._categorize(score),
            "reason": "Анализ не удался, использован упрощённый метод"
        }

    def _simple_score(self, vacancy: Dict[str, Any]) -> float:
        """Упрощённый скоринг без LLM."""
        score = 0.5  # Базовый скор
        
        title = vacancy.get("title", "").lower()
        description = vacancy.get("description", "").lower()
        
        # Ключевые слова
        keywords = ["ai", "machine learning", "python", "llm", "rag", "data"]
        for kw in keywords:
            if kw in title or kw in description:
                score += 0.1
        
        return min(score, 1.0)

    def _categorize(self, score: float) -> str:
        """Категоризация по скору."""
        if score >= 0.9:
            return "A"
        elif score >= 0.7:
            return "B"
        elif score >= 0.5:
            return "C"
        else:
            return "D"


class WriterAgent:
    """Агент генерации сопроводительных писем."""

    def __init__(self):
        self.llm_client = None

    def _get_llm_client(self):
        if self.llm_client is None:
            try:
                from app.llm_client import YandexGPTClient
                self.llm_client = YandexGPTClient()
            except Exception as e:
                logger.warning(f"⚠️ YandexGPT недоступен: {e}")
                self.llm_client = None
        return self.llm_client

    def generate_letter(self, vacancy: Dict[str, Any], resume_text: str) -> str:
        """Генерирует сопроводительное письмо."""
        llm = self._get_llm_client()
        
        if llm is None:
            return f"Уважаемые коллеги из {vacancy['company']}!\n\nМеня заинтересовала вакансия {vacancy['title']}."
        
        prompt = f"""
Напиши краткое сопроводительное письмо для вакансии.

=== ВАКАНСИЯ ===
{vacancy['title']} в {vacancy['company']}
{vacancy['description']}

=== РЕЗЮМЕ ===
{resume_text[:500]}

=== ТРЕБОВАНИЯ ===
- Максимум 150 слов
- Профессиональный тон
- Подчеркни релевантный опыт
- На русском языке
"""
        
        try:
            return llm.generate(prompt, temperature=0.3, max_tokens=300)
        except Exception as e:
            logger.error(f"❌ Ошибка генерации письма: {e}")
            return f"Сопроводительное письмо для {vacancy['title']} в {vacancy['company']}"


class NotifierAgent:
    """Агент уведомлений.
    
    Сохраняет результаты в JSON и (опционально) отправляет email.
    """

    def __init__(self, data_dir: str = "data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        self.sent_file = self.data_dir / "sent_vacancies.json"
        self.top_file = self.data_dir / "top_vacancies.json"

    def notify(self, analyzed_vacancies: List[Dict[str, Any]], letters: List[str]):
        """Сохраняет результаты и отправляет уведомления."""
        # Фильтруем только релевантные (score >= 0.7)
        relevant = [v for v in analyzed_vacancies if v["score"] >= 0.7]
        
        # Сортируем по скору
        relevant.sort(key=lambda x: x["score"], reverse=True)
        
        # Сохраняем топ вакансий
        top_data = []
        for i, v in enumerate(relevant[:10]):
            top_data.append({
                "title": v["vacancy"]["title"],
                "company": v["vacancy"]["company"],
                "salary": v["vacancy"]["salary"],
                "score": v["score"],
                "category": v["category"],
                "url": v["vacancy"]["url"],
                "letter": letters[i] if i < len(letters) else ""
            })
        
        with open(self.top_file, "w", encoding="utf-8") as f:
            json.dump(top_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"📊 Notifier: сохранено {len(top_data)} топ вакансий")
        
        # Сохраняем отправленные
        sent_data = []
        if self.sent_file.exists():
            with open(self.sent_file, "r", encoding="utf-8") as f:
                sent_data = json.load(f)
        
        for v in top_data:
            sent_data.append({
                "title": v["title"],
                "company": v["company"],
                "sent_at": datetime.now().isoformat()
            })
        
        with open(self.sent_file, "w", encoding="utf-8") as f:
            json.dump(sent_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"📧 Notifier: всего отправлено {len(sent_data)} вакансий")
        
        return {
            "total_found": len(analyzed_vacancies),
            "relevant": len(relevant),
            "sent": len(top_data)
        }


# === МОНИТОР ===

class JobHunterMonitor:
    """Главный класс монитора. Запускает полный цикл."""

    def __init__(self):
        self.scout = ScoutAgent()
        self.analyst = AnalystAgent()
        self.writer = WriterAgent()
        self.notifier = NotifierAgent(data_dir=CONFIG["data_dir"])
        
        # Загружаем резюме
        self.resume_text = self._load_resume()

    def _load_resume(self) -> str:
        """Загружает текст резюме."""
        resume_path = Path(CONFIG["resume_path"])
        if resume_path.exists():
            with open(resume_path, "r", encoding="utf-8") as f:
                return f.read()
        else:
            logger.warning(f"⚠️ Резюме не найдено: {resume_path}. Используем заглушку.")
            return "AI-инженер с опытом RAG, мульти-агентных систем, Python, FastAPI."

    def run_once(self) -> Dict[str, Any]:
        """Запускает один цикл поиска и обработки."""
        logger.info("🚀 Запуск мониторинга вакансий...")
        start_time = time.time()
        
        try:
            # 1. Scout: поиск вакансий
            vacancies = self.scout.search(
                keywords=CONFIG["search_keywords"],
                area=CONFIG["search_area"],
                max_results=CONFIG["max_results"]
            )
            
            if not vacancies:
                return {"success": False, "error": "Вакансии не найдены"}
            
            # 2. Analyst: анализ каждой вакансии
            analyzed = []
            for vacancy in vacancies:
                result = self.analyst.analyze(vacancy, self.resume_text)
                analyzed.append(result)
                logger.info(f"   📊 {vacancy['title']} в {vacancy['company']}: {result['score']:.2f} ({result['category']})")
            
            # 3. Writer: генерация писем для релевантных
            letters = []
            for v in analyzed:
                if v["score"] >= CONFIG["min_relevance_score"]:
                    letter = self.writer.generate_letter(v["vacancy"], self.resume_text)
                    letters.append(letter)
                else:
                    letters.append("")
            
            # 4. Notifier: сохранение результатов
            stats = self.notifier.notify(analyzed, letters)
            
            elapsed = time.time() - start_time
            
            logger.info(f"✅ Мониторинг завершён за {elapsed:.1f} сек")
            logger.info(f"   Найдено: {stats['total_found']}")
            logger.info(f"   Релевантных: {stats['relevant']}")
            logger.info(f"   Отправлено: {stats['sent']}")
            
            return {
                "success": True,
                "total_found": stats["total_found"],
                "relevant": stats["relevant"],
                "sent": stats["sent"],
                "error": None
            }
            
        except Exception as e:
            logger.error(f"❌ Ошибка мониторинга: {e}")
            return {
                "success": False,
                "total_found": 0,
                "relevant": 0,
                "sent": 0,
                "error": str(e)
            }


# === ЗАПУСК ===

def run_monitor_once() -> Dict[str, Any]:
    """Функция для вызова из Telegram-бота."""
    monitor = JobHunterMonitor()
    return monitor.run_once()


if __name__ == "__main__":
    result = run_monitor_once()
    
    print("\n" + "="*60)
    print("📊 РЕЗУЛЬТАТ МОНИТОРИНГА")
    print("="*60)
    print(f"✅ Успех: {result['success']}")
    print(f"📊 Найдено: {result['total_found']}")
    print(f"✅ Релевантных: {result['relevant']}")
    print(f"📧 Отправлено: {result['sent']}")
    if result['error']:
        print(f"❌ Ошибка: {result['error']}")
    print("="*60)