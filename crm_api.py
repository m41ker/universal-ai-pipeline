from fastapi import FastAPI
from typing import Any, Dict
import csv
import os

# 1. Создаем универсальное приложение
app = FastAPI(
    title="Универсальная CRM API",
    description="Принимает любые структурированные данные от AI-пайплайна",
    version="2.0.0"
)

CSV_FILE = "universal_leads.csv" # Используем отдельный файл для универсальных данных

def ensure_csv(headers: list):
    """Создает CSV с нужными заголовками, если файла нет."""
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(headers)

# 2. Универсальный эндпоинт: принимает ЛЮБОЙ словарь (Dict)
@app.post("/leads")
def create_lead(lead_data: Dict[str, Any]):
    # Получаем названия полей из пришедшего JSON
    headers = list(lead_data.keys())
    
    # Гарантируем, что CSV создан с правильными заголовками
    ensure_csv(headers)
    
    # Записываем данные. Преобразуем всё в строки, так как CSV работает только с текстом
    with open(CSV_FILE, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        row_data = {k: str(v) for k, v in lead_data.items()}
        writer.writerow(row_data)
        
    return {"message": "Данные успешно сохранены", "received_fields": headers}

# 3. Эндпоинт для просмотра всех записей
@app.get("/leads")
def get_leads():
    if not os.path.exists(CSV_FILE):
        return []
    with open(CSV_FILE, "r", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))