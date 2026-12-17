"""
FastAPI приложение Universal AI Pipeline.
"""

from fastapi import FastAPI, HTTPException # type: ignore
from pydantic import BaseModel
from typing import Optional
import os
from pathlib import Path
from dotenv import load_dotenv

# Загружаем .env
load_dotenv()

from app.pipeline import Pipeline
from app.llm_client import YandexGPTClient


app = FastAPI(
    title="Universal AI Pipeline",
    description="API для обработки заявок с RAG и YandexGPT",
    version="1.0.0"
)


class ProcessRequest(BaseModel):
    """Запрос на обработку заявки."""
    raw_text: str
    client_id: str = "client_1"
    search_mode: str = "hybrid_rerank"


class ProcessResponse(BaseModel):
    """Ответ после обработки заявки."""
    status: str
    data: dict
    context_used: bool
    search_mode: str


@app.get("/")
def root():
    """Корневой endpoint."""
    return {
        "service": "Universal AI Pipeline",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
def health():
    """Endpoint для проверки здоровья (используется Docker healthcheck)."""
    return {"status": "healthy"}


@app.post("/pipeline/process", response_model=ProcessResponse)
def process_order(request: ProcessRequest):
    """Обработать входящую заявку."""
    try:
        pipeline = Pipeline(
            client_id=request.client_id,
            search_mode=request.search_mode
        )
        result = pipeline.process(request.raw_text)
        return ProcessResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/pipeline/stats")
def pipeline_stats():
    """Статистика базы знаний."""
    from app.knowledge_base import KnowledgeBase
    kb = KnowledgeBase()
    return kb.get_stats()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)