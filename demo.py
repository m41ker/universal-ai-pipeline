"""
Демо-скрипт универсального AI-пайплайна.
Показывает работу на 3 разных бизнесах одной командой.

Запуск: python demo.py
"""

import sys
import os

# Добавляем корень проекта в путь, чтобы импорты работали
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.pipeline import run_pipeline


def print_separator(title: str):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def run_demo():
    """Запускает демо на 3 бизнесах."""
    
    # ===== КЕЙС 1: ЗАВОД АРМАТУРЫ =====
    print_separator("КЕЙС 1: ЗАВОД АРМАТУРЫ — Отдел снабжения")
    
    armatura_message = """
    Добрый день! Это ООО 'МеталлТорг'.
    Предлагаем поставку арматуры А500С по ГОСТ 34028-2016.
    Объем: 60 тонн. Цена: 55000 руб/тонна.
    Контакт: Сергей, +7-916-123-45-67.
    Нужно отгрузить срочно, до конца недели!
    """
    
    result_1 = run_pipeline("armatura_factory", armatura_message)
    
    print("\n📋 Извлеченные данные:")
    for key, value in result_1.items():
        if key not in ["validation_status", "kb_warnings"]:
            print(f"   {key}: {value}")
    
    print(f"\n✅ Статус: {result_1.get('validation_status')}")
    if result_1.get("kb_warnings") and result_1["kb_warnings"] != "Нет":
        print(f"⚠️  Предупреждения: {result_1['kb_warnings']}")
    
    # ===== КЕЙС 2: ЛОГИСТИЧЕСКАЯ КОМПАНИЯ =====
    print_separator("КЕЙС 2: ЛОГИСТИЧЕСКАЯ КОМПАНИЯ 'Грузовоз'")
    
    logistics_message = """
    Здравствуйте! Мы ООО 'ТехноСнаб'.
    Нужно перевезти 500 кг электронного оборудования из Москвы в Казань.
    Груз хрупкий, требуется доставка до 25 декабря.
    Контакт: Иван, +7-999-888-77-66.
    """
    
    result_2 = run_pipeline("logistics_company", logistics_message)
    
    print("\n📋 Извлеченные данные:")
    for key, value in result_2.items():
        if key not in ["validation_status", "kb_warnings"]:
            print(f"   {key}: {value}")
    
    print(f"\n✅ Статус: {result_2.get('validation_status')}")
    if result_2.get("kb_warnings") and result_2["kb_warnings"] != "Нет":
        print(f"⚠️  Предупреждения: {result_2['kb_warnings']}")
    
    # ===== КЕЙС 3: СТОМАТОЛОГИЧЕСКАЯ КЛИНИКА =====
    print_separator("КЕЙС 3: СТОМАТОЛОГИЧЕСКАЯ КЛИНИКА 'Улыбка'")
    
    dental_message = """
    Добрый день! Меня зовут Анна Петрова.
    У меня сильно болит зуб с правой стороны, нужна срочная помощь.
    Есть ДМС от Ингосстраха.
    Могу подойти сегодня после 18:00.
    Телефон: +7-903-555-44-33.
    """
    
    result_3 = run_pipeline("dental_clinic", dental_message)
    
    print("\n📋 Извлеченные данные:")
    for key, value in result_3.items():
        if key not in ["validation_status", "kb_warnings"]:
            print(f"   {key}: {value}")
    
    print(f"\n✅ Статус: {result_3.get('validation_status')}")
    if result_3.get("kb_warnings") and result_3["kb_warnings"] != "Нет":
        print(f"⚠️  Предупреждения: {result_3['kb_warnings']}")
    
    # ===== ИТОГ =====
    print_separator("🎯 ИТОГ ДЕМО")
    print("""
    ✅ Один и тот же код (core/pipeline.py) работает для 3 разных бизнесов
    ✅ Меняется только конфиг (YAML) и база знаний (JSON)
    ✅ ИИ извлекает данные, валидирует по справочнику, сохраняет в память
    ✅ FastAPI принимает любые данные без переписывания кода
    
    📊 Адаптация под новый бизнес = 15 минут (написать YAML-конфиг)
    """)


if __name__ == "__main__":
    print("\n🚀 ЗАПУСК ДЕМО УНИВЕРСАЛЬНОГО AI-ПАЙПЛАЙНА")
    print("Показываем работу на 3 разных бизнесах...\n")
    run_demo()