from core.pipeline import run_pipeline

supplier_message = """
Добрый день! Это ООО 'МеталлТорг'. 
Предлагаем поставку арматуры марки А999 (несуществующая) по ГОСТ 00000-0000 (несуществующий).
Объем: 60 тонн. Цена: 55000 руб/тонна.
Контакт: Сергей, +7-916-123-45-67.
Нужно отгрузить срочно!
"""

result = run_pipeline("armatura_factory", supplier_message)
print("\n📋 Итоговый результат:")
for key, value in result.items():
    print(f"  {key}: {value}")