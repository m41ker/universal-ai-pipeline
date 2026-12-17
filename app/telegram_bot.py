"""
Telegram Bot для управления AI Job Hunter.
Позволяет запускать поиск, смотреть статус и получать топ вакансий.
Поддерживает список SOCKS5/HTTP прокси с автоматическим переключением.
Прокси читаются из файла proxies_fixed.txt (обходит лимит Windows 32767 символов).
"""

import os
import json
import time
import logging
from pathlib import Path
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes, CallbackQueryHandler
from telegram.request import HTTPXRequest


# Загружаем .env
load_dotenv()


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# === ЗАГЛУШКА МОНИТОРА ===
# Файл monitor.py находится в проекте AIJobHunter, а не здесь.
# Используем заглушку для демонстрации работы бота.

def run_monitor_once():
    """Заглушка: имитация запуска поиска вакансий."""
    logger.warning("⚠️ Монитор вакансий не подключён — используется заглушка")
    return {
        "success": True,
        "total_found": 0,
        "relevant": 0,
        "sent": 0,
        "error": None
    }


# === МЕНЕДЖЕР ПРОКСИ ===

class ProxyManager:
    """
    Менеджер прокси с автоматическим переключением.
    Читает прокси из файла proxies_fixed.txt (обходит лимит Windows).
    При запуске бота перебирает прокси до нахождения рабочего.
    """

    PROXIES_FILE = "proxies_fixed.txt"

    def __init__(self):
        """Инициализирует менеджер прокси. Читает из файла."""
        self.proxies = []
        self.working_proxy = None
        self.failed_proxies = set()
        
        # Читаем прокси из файла
        if Path(self.PROXIES_FILE).exists():
            with open(self.PROXIES_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
            self.proxies = [p.strip() for p in content.split(",") if p.strip()]
            logger.info(f"📁 Прокси загружены из файла {self.PROXIES_FILE}")
        else:
            logger.warning(f"⚠️ Файл {self.PROXIES_FILE} не найден")
            logger.warning(f"💡 Создай файл proxies_fixed.txt со списком прокси через запятую")
        
        logger.info(f"🔗 Всего прокси: {len(self.proxies)}")
        if self.proxies:
            logger.info(f"   Первые 5: {self.proxies[:5]}")

    def get_working_proxy(self, timeout: int = 10) -> str:
        """
        Находит рабочий прокси перебором.
        
        Args:
            timeout: таймаут подключения в секундах
            
        Returns:
            URL рабочего прокси
            
        Raises:
            RuntimeError: если ни один прокси не работает
        """
        # Если уже нашли рабочий — возвращаем его
        if self.working_proxy:
            return self.working_proxy
        
        import httpx
        
        for proxy in self.proxies:
            if proxy in self.failed_proxies:
                continue
            
            logger.info(f"🔍 Тестируем прокси: {proxy}")
            
            try:
                with httpx.Client(proxy=proxy, timeout=timeout) as client:
                    response = client.get("https://api.telegram.org", timeout=timeout)
                    
                    if response.status_code == 200:
                        self.working_proxy = proxy
                        logger.info(f"✅ Рабочий прокси найден: {proxy}")
                        return proxy
                    else:
                        logger.warning(f"⚠️ Прокси вернул статус {response.status_code}")
                        
            except Exception as e:
                logger.warning(f"❌ Прокси не работает: {type(e).__name__}")
                self.failed_proxies.add(proxy)
        
        raise RuntimeError(
            f"❌ Ни один прокси не работает. Проверено: {len(self.proxies)}, "
            f"упавших: {len(self.failed_proxies)}"
        )


# === БОТ ===

class JobHunterBot:
    """Telegram-бот для управления Job Hunter."""

    def __init__(self):
        self.token = os.getenv("TELEGRAM_BOT_TOKEN")
        
        if not self.token:
            raise ValueError("❌ TELEGRAM_BOT_TOKEN не найден в .env")
        
        # Инициализируем менеджер прокси (читает из файла proxies_fixed.txt)
        self.proxy_manager = ProxyManager()
        
        # Путь к данным Job Hunter
        self.data_path = Path("data")
        self.data_path.mkdir(parents=True, exist_ok=True)
        self.sent_vacancies_file = self.data_path / "sent_vacancies.json"
        self.top_vacancies_file = self.data_path / "top_vacancies.json"
        
        logger.info(f"🤖 Telegram Bot инициализирован")

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /start — приветствие."""
        welcome_text = (
            "🤖 <b>AI Job Hunter Bot</b>\n\n"
            "Я управляю системой автоматического поиска вакансий.\n\n"
            "📋 <b>Доступные команды:</b>\n"
            "/search — Запустить поиск вакансий\n"
            "/status — Показать статус системы\n"
            "/top — Показать топ-5 вакансий\n"
            "/settings — Настройки поиска\n"
            "/help — Справка\n\n"
            "Нажми на кнопку ниже или введи команду:"
        )
        
        keyboard = [
            [InlineKeyboardButton("🔍 Запустить поиск", callback_data="search")],
            [InlineKeyboardButton("📊 Статус", callback_data="status")],
            [InlineKeyboardButton("🏆 Топ вакансий", callback_data="top")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(welcome_text, parse_mode="HTML", reply_markup=reply_markup)

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /help — справка."""
        help_text = (
            "📖 <b>Справка по командам</b>\n\n"
            "/start — Приветствие и меню\n"
            "/search — Запустить поиск вакансий на hh.ru\n"
            "/status — Показать статус системы\n"
            "/top — Показать топ-5 лучших вакансий\n"
            "/settings — Настройки поиска\n"
            "/help — Эта справка\n\n"
            "💡 <b>Как это работает:</b>\n"
            "1. Бот запускает 4 AI-агента\n"
            "2. Scout ищет вакансии на hh.ru\n"
            "3. Analyst оценивает релевантность\n"
            "4. Writer генерирует сопроводительные письма\n"
            "5. Notifier отправляет дайджест на email\n\n"
            "⚙️ <b>Технологии:</b>\n"
            "Python, FastAPI, YandexGPT, Playwright, ChromaDB"
        )
        
        await update.message.reply_text(help_text, parse_mode="HTML")

    async def search(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /search — запуск поиска вакансий."""
        await update.message.reply_text("🔍 Запускаю поиск вакансий... Это займёт 5-10 минут.")
        
        try:
            context.application.create_task(self._run_search(update, context))
        except Exception as e:
            logger.error(f"❌ Ошибка запуска поиска: {e}")
            await update.message.reply_text(f"❌ Ошибка: {str(e)}")

    async def _run_search(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Асинхронный запуск поиска."""
        try:
            result = run_monitor_once()
            
            if result["success"]:
                await update.message.reply_text(
                    f"✅ Поиск завершён!\n\n"
                    f"📊 Найдено вакансий: {result['total_found']}\n"
                    f"✅ Релевантных: {result['relevant']}\n"
                    f"📧 Отправлено на email: {result['sent']}"
                )
            else:
                await update.message.reply_text(f"❌ Ошибка поиска: {result['error']}")
                
        except Exception as e:
            logger.error(f"❌ Ошибка поиска: {e}")
            await update.message.reply_text(f"❌ Ошибка: {str(e)}")

    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /status — показать статус системы."""
        await update.message.reply_text("📊 Загружаю статус системы...")
        
        try:
            sent_count = 0
            if self.sent_vacancies_file.exists():
                with open(self.sent_vacancies_file, "r", encoding="utf-8") as f:
                    sent_data = json.load(f)
                    sent_count = len(sent_data)
            
            top_count = 0
            if self.top_vacancies_file.exists():
                with open(self.top_vacancies_file, "r", encoding="utf-8") as f:
                    top_data = json.load(f)
                    top_count = len(top_data)
            
            status_text = (
                f"📊 <b>Статус системы</b>\n\n"
                f"✅ Бот работает\n"
                f"📧 Отправлено вакансий: {sent_count}\n"
                f"🏆 Топ вакансий в базе: {top_count}\n\n"
                f"⚙️ <b>Настройки:</b>\n"
                f"Регион: Москва (ID: 1)\n"
                f"Мин. зарплата: 200 000 ₽\n"
                f"Ключевые слова: AI, ML, Data Science"
            )
            
            await update.message.reply_text(status_text, parse_mode="HTML")
            
        except Exception as e:
            logger.error(f"❌ Ошибка получения статуса: {e}")
            await update.message.reply_text(f"❌ Ошибка: {str(e)}")

    async def top(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /top — показать топ-5 вакансий."""
        await update.message.reply_text("🏆 Загружаю топ вакансий...")
        
        try:
            if not self.top_vacancies_file.exists():
                await update.message.reply_text("⚠️ Топ вакансий пока пуст. Запусти /search.")
                return
            
            with open(self.top_vacancies_file, "r", encoding="utf-8") as f:
                top_data = json.load(f)
            
            if not top_data:
                await update.message.reply_text("⚠️ Топ вакансий пуст.")
                return
            
            top_5 = top_data[:5]
            
            message = "🏆 <b>Топ-5 вакансий</b>\n\n"
            
            for i, vacancy in enumerate(top_5, 1):
                title = vacancy.get("title", "Без названия")
                company = vacancy.get("company", "Неизвестно")
                salary = vacancy.get("salary", "Не указана")
                score = vacancy.get("score", 0)
                url = vacancy.get("url", "")
                
                message += (
                    f"<b>{i}. {title}</b>\n"
                    f"🏢 {company}\n"
                    f"💰 {salary}\n"
                    f"⭐ Релевантность: {score:.0%}\n"
                    f"🔗 {url}\n\n"
                )
            
            await update.message.reply_text(message, parse_mode="HTML", disable_web_page_preview=True)
            
        except Exception as e:
            logger.error(f"❌ Ошибка получения топа: {e}")
            await update.message.reply_text(f"❌ Ошибка: {str(e)}")

    async def settings(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /settings — настройки поиска."""
        settings_text = (
            "⚙️ <b>Настройки поиска</b>\n\n"
            "📍 <b>Регион:</b> Москва (ID: 1)\n"
            "💰 <b>Мин. зарплата:</b> 200 000 ₽\n"
            "🔑 <b>Ключевые слова:</b> AI, ML, Data Science, Python\n"
            "📧 <b>Email для дайджеста:</b> ai-mikhail.pro@yandex.ru\n\n"
            "💡 Чтобы изменить настройки, отредактируй файл <code>config/settings.yaml</code>"
        )
        
        await update.message.reply_text(settings_text, parse_mode="HTML")

    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик кнопок."""
        query = update.callback_query
        await query.answer()
        
        if query.data == "search":
            await self.search(update, context)
        elif query.data == "status":
            await self.status(update, context)
        elif query.data == "top":
            await self.top(update, context)

    def run(self):
        """Запуск бота с автоматическим выбором рабочего прокси."""
        logger.info(f"🚀 Запуск Telegram Bot...")
        
        application = None
        
        # Пробуем найти рабочий прокси
        if self.proxy_manager and self.proxy_manager.proxies:
            try:
                working_proxy = self.proxy_manager.get_working_proxy(timeout=10)
                logger.info(f"🔗 Используем прокси: {working_proxy}")
                
                request = HTTPXRequest(
                    proxy=working_proxy,
                    connection_pool_size=8
                )
                application = Application.builder() \
                    .token(self.token) \
                    .request(request) \
                    .build()
                    
            except RuntimeError as e:
                logger.error(str(e))
                logger.warning("⚠️ Запуск без прокси...")
        
        # Если прокси не настроен или не работает — пробуем без него
        if application is None:
            logger.warning("⚠️ Запуск без прокси (прямое подключение)")
            application = Application.builder().token(self.token).build()
        
        # Регистрируем обработчики команд
        application.add_handler(CommandHandler("start", self.start))
        application.add_handler(CommandHandler("help", self.help_command))
        application.add_handler(CommandHandler("search", self.search))
        application.add_handler(CommandHandler("status", self.status))
        application.add_handler(CommandHandler("top", self.top))
        application.add_handler(CommandHandler("settings", self.settings))
        
        # Регистрируем обработчик кнопок
        application.add_handler(CallbackQueryHandler(self.button_handler))
        
        logger.info(f"✅ Бот запущен. Ожидаю команды...")
        application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    bot = JobHunterBot()
    bot.run()