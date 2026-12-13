from core.memory import AgentMemory

# Инициализируем память (подключаемся к существующей БД)
memory = AgentMemory("agent_memory.db")

# Получаем статистику по заводу арматуры
print("=" * 70)
print("📊 СТАТИСТИКА КЛИЕНТОВ: ЗАВОД АРМАТУРЫ")
print("=" * 70)

stats = memory.get_all_clients_stats("Завод арматуры - отдел снабжения")

if not stats:
    print("❌ Нет данных. Сначала запусти test_memory.py, чтобы создать заявки.")
else:
    # Красивый вывод в виде таблицы
    print(f"{'Клиент':<30} {'Всего':<8} {'Одобрено':<10} {'Требует проверки':<18}")
    print("-" * 70)
    
    for client in stats:
        client_id = client["client_id"][:28]  # Обрезаем длинное имя
        total = client["total_deals"]
        approved = client["approved"]
        needs_review = client["needs_review"]
        
        print(f"{client_id:<30} {total:<8} {approved:<10} {needs_review:<18}")
    
    print("-" * 70)
    print(f"✅ Всего клиентов: {len(stats)}")
    print(f"📈 Всего заявок: {sum(c['total_deals'] for c in stats)}")
    print(f"✅ Одобрено: {sum(c['approved'] for c in stats)}")
    print(f"⚠️ Требуют проверки: {sum(c['needs_review'] for c in stats)}")

print("=" * 70)

# Закрываем соединение
memory.close()