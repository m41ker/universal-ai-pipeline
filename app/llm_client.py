"""
LLM Client: обёртка для YandexGPT API.
Поддерживает YandexGPT и OpenAI (для гибкости).
Автоматически загружает .env из корня проекта.
Добавлен retry при сетевых ошибках.
"""

import os
import time
import logging
import requests
from typing import Optional, Dict, Any
from pathlib import Path
from dotenv import load_dotenv


# Загружаем .env из корня проекта
_project_root = Path(__file__).parent.parent
load_dotenv(_project_root / ".env")


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class YandexGPTClient:
    """Клиент для YandexGPT API."""

    API_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"

    def __init__(
        self,
        api_key: Optional[str] = None,
        folder_id: Optional[str] = None,
        model: str = "yandexgpt-lite"
    ):
        self.api_key = api_key or os.getenv("YANDEX_API_KEY")
        self.folder_id = folder_id or os.getenv("YANDEX_FOLDER_ID")
        
        if not self.api_key or not self.folder_id:
            raise ValueError(
                "❌ YANDEX_API_KEY или YANDEX_FOLDER_ID не найдены. "
                "Добавь их в .env файл в корне проекта."
            )
        
        self.model_uri = f"gpt://{self.folder_id}/{model}/latest"
        
        logger.info(f"🤖 YandexGPT клиент инициализирован")
        logger.info(f"   Модель: {model}")
        logger.info(f"   Model URI: {self.model_uri}")

    def generate(
        self,
        prompt: str,
        system_prompt: str = "Ты — полезный ассистент.",
        temperature: float = 0.2,
        max_tokens: int = 1000,
        max_retries: int = 3,
        retry_delay: float = 2.0
    ) -> str:
        """
        Генерирует текст через YandexGPT с retry при сетевых ошибках.
        
        Args:
            prompt: пользовательский промпт
            system_prompt: системный промпт
            temperature: температура (0.0-1.0)
            max_tokens: максимум токенов
            max_retries: количество повторных попыток
            retry_delay: задержка между попытками (сек)
        """
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Api-Key {self.api_key}",
            "x-folder-id": self.folder_id
        }
        
        payload = {
            "modelUri": self.model_uri,
            "completionOptions": {
                "stream": False,
                "temperature": temperature,
                "maxTokens": str(max_tokens)
            },
            "messages": [
                {"role": "system", "text": system_prompt},
                {"role": "user", "text": prompt}
            ]
        }
        
        last_error = None
        
        for attempt in range(1, max_retries + 1):
            try:
                response = requests.post(
                    self.API_URL,
                    headers=headers,
                    json=payload,
                    timeout=30
                )
                
                if response.status_code == 429:
                    # Rate limit — ждём дольше
                    wait_time = retry_delay * attempt * 2
                    logger.warning(f"⚠️ Rate limit. Ждём {wait_time} сек...")
                    time.sleep(wait_time)
                    continue
                
                if response.status_code != 200:
                    error_msg = f"YandexGPT статус {response.status_code}: {response.text[:200]}"
                    logger.error(f"❌ {error_msg}")
                    raise Exception(error_msg)
                
                data = response.json()
                alternatives = data.get("result", {}).get("alternatives", [])
                
                if not alternatives:
                    raise Exception("Пустой ответ от YandexGPT")
                
                result_text = alternatives[0].get("message", {}).get("text", "")
                
                logger.info(f"✅ YandexGPT ответ: {len(result_text)} символов")
                return result_text
                
            except requests.exceptions.ConnectionError as e:
                last_error = e
                if attempt < max_retries:
                    logger.warning(f"⚠️ Сетевая ошибка (попытка {attempt}/{max_retries}): {e}")
                    logger.info(f"   Повтор через {retry_delay} сек...")
                    time.sleep(retry_delay)
                else:
                    logger.error(f"❌ Все {max_retries} попыток не удались: {e}")
                    raise
            except requests.exceptions.Timeout as e:
                last_error = e
                if attempt < max_retries:
                    logger.warning(f"⚠️ Таймаут (попытка {attempt}/{max_retries}): {e}")
                    time.sleep(retry_delay)
                else:
                    raise
            except Exception as e:
                # Не сетевые ошибки (401, 404, валидация) — не retry
                logger.error(f"❌ Ошибка YandexGPT: {e}")
                raise
        
        raise last_error


class OpenAIClient:
    """Клиент для OpenAI API (альтернатива)."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-3.5-turbo"
    ):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model
        
        if not self.api_key:
            raise ValueError("❌ OPENAI_API_KEY не найден в .env")
        
        logger.info(f"🤖 OpenAI клиент инициализирован (модель: {model})")

    def generate(
        self,
        prompt: str,
        system_prompt: str = "Ты — полезный ассистент.",
        temperature: float = 0.2,
        max_tokens: int = 1000
    ) -> str:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        
        payload = {
            "model": self.model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ]
        }
        
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers=headers,
            json=payload,
            timeout=30
        )
        
        if response.status_code != 200:
            raise Exception(f"OpenAI статус {response.status_code}: {response.text[:200]}")
        
        data = response.json()
        return data["choices"][0]["message"]["content"]


def create_llm_client(provider: str = "yandex") -> Any:
    """Фабрика для создания LLM-клиента."""
    if provider == "yandex":
        return YandexGPTClient()
    elif provider == "openai":
        return OpenAIClient()
    else:
        raise ValueError(f"Неизвестный провайдер: {provider}")