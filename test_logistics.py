from core.pipeline import run_pipeline

client_message = """
Добрый день! Мы ООО 'ТехноСнаб'. 
Нужно перевезти 500 кг радиоактивных отходов из Москвы в Казань. 
Груз хрупкий, требуется доставка до 25 декабря.
"""

print("🚀 Запуск пайплайна для логистики...")
result = run_pipeline("logistics_company", client_message)

print("\n📋 Итоговый результат:")
for key, value in result.items():
    print(f"  {key}: {value}")