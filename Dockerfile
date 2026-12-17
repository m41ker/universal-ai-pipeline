# Используем официальный образ Python 3.12 (slim — лёгкий)
FROM python:3.12-slim

# Метаданные
LABEL maintainer="Mikhail Ignatov <ai-mikhail.pro@yandex.ru>"
LABEL description="Universal AI Pipeline with RAG and YandexGPT"

# Переменные окружения
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_NO_CACHE_DIR=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
ENV PIP_ROOT_USER_ACTION=ignore

# Рабочая директория внутри контейнера
WORKDIR /app

# Системные зависимости
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Копируем облегчённый requirements (без sentence-transformers и torch)
COPY requirements-docker.txt requirements.txt

# Устанавливаем зависимости через официальный PyPI
# (зеркало Яндекса устарело и не содержит новые версии)
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# Копируем код проекта
COPY . .

# Создаём папки для данных
RUN mkdir -p knowledge_base/chroma_db \
         knowledge_base/documents/client_1 \
         data

# Открываем порт для FastAPI
EXPOSE 8000

# Команда запуска (FastAPI)
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]