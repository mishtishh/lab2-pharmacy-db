# Лабораторна робота №2 — аптечна база даних

Продовження лабораторної роботи №1 для предметної області «Товари в мережі аптек».
Варіант 19: індекси B-tree та BRIN, тригер BEFORE UPDATE OR DELETE.

## Файли

- Звіт_ЛР2.pdf / Звіт_ЛР2.docx — звіт.
- orm_models.py — SQLAlchemy 2.x-моделі шести таблиць.
- sql_indexes.sql — B-tree/BRIN індекси та приклади EXPLAIN.
- sql_triggers.sql — таблиця аудиту й тригер для inventory.
- pharmacy_network.sql — схема й демонстраційні дані з ЛР №1.
- ER_діаграма_з_diagrams_net.png, Реляційна_схема_з_diagrams_net.png — діаграми з ЛР №1.

## Запуск

1. Створіть окрему тестову базу PostgreSQL і виконайте pharmacy_network.sql.
2. Встановіть Python-залежності: py -m pip install -r requirements.txt.
3. Імпортуйте моделі з orm_models.py у застосунок SQLAlchemy.
4. Виконайте sql_indexes.sql і sql_triggers.sql у тестовій БД.
5. Перевірте тригер і запити EXPLAIN (ANALYZE, BUFFERS).

Не запускайте експериментальні зміни на робочій базі без резервної копії.
Фактичні вимірювання потребують запуску на локальній БД і не підмінені синтетичними результатами у звіті.
