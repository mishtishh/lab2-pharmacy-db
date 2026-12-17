"""Model: PostgreSQL transactions, safe identifiers, CRUD, SQL generation and search."""
from pathlib import Path
from time import perf_counter

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


TABLES = ("pharmacy_chain", "pharmacy", "category", "manufacturer", "product", "inventory")
ROOT = Path(__file__).resolve().parent


class AppError(Exception):
    """A message safe to display to the user."""


def friendly_error(error):
    code = error.sqlstate or ""
    if code == "P0001":
        return error.diag.message_primary or "Порушення правила обліку запасів."
    messages = {
        "23503": "Порушення зовнішнього ключа: батьківського запису немає або на запис посилаються інші таблиці.",
        "23505": "Запис із таким унікальним значенням або первинним ключем уже існує.",
        "23502": "Обов’язкове поле не може бути порожнім (NOT NULL).",
        "23514": "Значення порушує CHECK: кількість і ціна не можуть бути від’ємними.",
        "22001": "Текст перевищує дозволену довжину.",
        "22003": "Число виходить за дозволені межі типу даних.",
        "22P02": "Неправильний формат значення.",
        "22007": "Неправильний формат дати.",
        "22008": "Некоректна дата.",
        "42501": "Недостатньо прав для цієї операції.",
        "42P01": "Таблицю не знайдено. Перевірте назву БД і виконайте schema.sql.",
        "40001": "Конфлікт одночасних транзакцій. Повторіть операцію.",
        "40P01": "Конфлікт блокувань. Повторіть операцію.",
    }
    return messages.get(code, "Операцію не виконано. Перевірте підключення та структуру БД.")


class PharmacyModel:
    def __init__(self, settings):
        try:
            self.connection = psycopg.connect(**settings, autocommit=True, row_factory=dict_row)
        except psycopg.Error:
            raise AppError("Не вдалося підключитися до PostgreSQL. Перевірте сервер, БД, користувача і пароль.") from None

    def close(self):
        self.connection.close()

    def execute(self, query, params=()):
        start = perf_counter()
        try:
            with self.connection.transaction():
                with self.connection.cursor() as cur:
                    cur.execute(query, params)
                    rows = cur.fetchall() if cur.description else []
                    count = cur.rowcount
            return rows, (perf_counter() - start) * 1000, count
        except psycopg.Error as error:
            raise AppError(friendly_error(error)) from None

    def metadata(self, table):
        if table not in TABLES:
            raise AppError("Невідома таблиця.")
        rows, _, _ = self.execute("""
            SELECT c.column_name AS name, c.data_type AS type,
                   c.is_nullable = 'YES' AS nullable,
                   c.is_identity = 'YES' AS identity,
                   c.column_default AS default_value,
                   c.character_maximum_length AS max_length,
                   EXISTS (
                     SELECT 1 FROM information_schema.table_constraints tc
                     JOIN information_schema.key_column_usage k
                       ON k.constraint_name=tc.constraint_name
                      AND k.constraint_schema=tc.constraint_schema
                      AND k.table_name=tc.table_name
                     WHERE tc.table_schema=c.table_schema AND tc.table_name=c.table_name
                       AND tc.constraint_type='PRIMARY KEY' AND k.column_name=c.column_name
                   ) AS pk
            FROM information_schema.columns c
            WHERE c.table_schema='public' AND c.table_name=%s
            ORDER BY c.ordinal_position
        """, (table,))
        if not rows:
            raise AppError("Таблицю не знайдено. Виконайте schema.sql у потрібній БД.")
        return rows

    def _validated(self, table, values):
        fields = self.metadata(table)
        if not values or not set(values).issubset({f["name"] for f in fields}):
            raise AppError("Порожній набір або невідомі поля.")
        return fields

    def _key(self, table, key):
        fields = self._validated(table, key)
        if set(key) != {f["name"] for f in fields if f["pk"]}:
            raise AppError("Потрібно вказати всі складові первинного ключа.")
        return sql.SQL(" AND ").join(
            sql.SQL("{} = %s").format(sql.Identifier(name)) for name in key
        )

    def browse(self, table, page=1, size=20):
        fields = self.metadata(table)
        if page < 1 or not 1 <= size <= 100:
            raise AppError("Неправильні параметри сторінки.")
        order = sql.SQL(", ").join(sql.Identifier(f["name"]) for f in fields if f["pk"])
        return self.execute(
            sql.SQL("SELECT * FROM public.{} ORDER BY {} LIMIT %s OFFSET %s").format(
                sql.Identifier(table), order), (size, (page - 1) * size))

    def insert(self, table, values):
        self._validated(table, values)
        query = sql.SQL("INSERT INTO public.{} ({}) VALUES ({}) RETURNING *").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, values)),
            sql.SQL(", ").join(sql.Placeholder() for _ in values))
        return self.execute(query, tuple(values.values()))

    def update(self, table, key, values):
        self._validated(table, values)
        condition = self._key(table, key)
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(name)) for name in values)
        return self.execute(
            sql.SQL("UPDATE public.{} SET {} WHERE {} RETURNING *").format(
                sql.Identifier(table), assignments, condition),
            tuple(values.values()) + tuple(key.values()))

    def delete(self, table, key):
        condition = self._key(table, key)
        return self.execute(
            sql.SQL("DELETE FROM public.{} WHERE {} RETURNING *").format(
                sql.Identifier(table), condition), tuple(key.values()))

    def generate(self, count):
        if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 1_000_000:
            raise AppError("Кількість має бути цілим числом від 1 до 1 000 000.")
        rows, _, _ = self.execute("""
            SELECT EXISTS(SELECT 1 FROM category) AS categories,
                   EXISTS(SELECT 1 FROM manufacturer) AS manufacturers,
                   EXISTS(SELECT 1 FROM pharmacy) AS pharmacies
        """)
        if not all(rows[0].values()):
            raise AppError("Спочатку додайте хоча б одну категорію, виробника й аптеку.")
        return self.execute(GENERATION_SQL, (count,))

    def search(self, number, params):
        if number not in (1, 2, 3):
            raise AppError("Невідомий пошуковий запит.")
        query = SEARCH_SQL[number]
        return self.execute(query, params)


GENERATION_SQL = "-- One parameter: number of products and corresponding inventory rows to add.\n-- All random values and foreign-key selection are evaluated by PostgreSQL.\nWITH refs AS MATERIALIZED (\n    SELECT ARRAY(SELECT category_id FROM category ORDER BY category_id) AS categories,\n           ARRAY(SELECT manufacturer_id FROM manufacturer ORDER BY manufacturer_id) AS manufacturers,\n           ARRAY(SELECT pharmacy_id FROM pharmacy ORDER BY pharmacy_id) AS pharmacies\n), ids AS MATERIALIZED (\n    SELECT nextval(pg_get_serial_sequence('public.product', 'product_id')) AS id\n    FROM generate_series(1, %s)\n), new_products AS (\n    INSERT INTO product\n        (product_id, category_id, manufacturer_id, product_name, dosage_form, prescription_required)\n    SELECT id,\n           categories[1 + floor(random() * cardinality(categories))::int],\n           manufacturers[1 + floor(random() * cardinality(manufacturers))::int],\n           'Тестовий товар #' || id,\n           (ARRAY['таблетки', 'капсули', 'сироп', 'порошок'])[1 + floor(random()*4)::int],\n           random() < 0.4\n    FROM ids CROSS JOIN refs\n    RETURNING product_id\n), new_inventory AS (\n    INSERT INTO inventory (pharmacy_id, product_id, expiry_date, quantity, retail_price)\n    SELECT pharmacies[1 + floor(random() * cardinality(pharmacies))::int],\n           product_id,\n           DATE '2027-01-01' + floor(random()*1095)::int,\n           floor(random()*501)::int,\n           round((10 + random()*1990)::numeric, 2)\n    FROM new_products CROSS JOIN refs\n    RETURNING product_id\n)\nSELECT (SELECT count(*) FROM new_products) AS products_added,\n       (SELECT count(*) FROM new_inventory) AS inventory_added;\n"
SEARCH_SQL = {1: '-- Parameters: product LIKE pattern, prescription_required boolean.\nSELECT p.product_id, p.product_name, p.dosage_form,\n       c.category_name, m.manufacturer_name, p.prescription_required\nFROM product p\nJOIN category c ON c.category_id = p.category_id\nJOIN manufacturer m ON m.manufacturer_id = p.manufacturer_id\nWHERE p.product_name LIKE %s AND p.prescription_required = %s\nORDER BY p.product_id\nLIMIT 25;\n', 2: '-- Parameters: city LIKE pattern, minimum/maximum price, earliest/latest expiry.\nSELECT a.pharmacy_name, a.city, p.product_name,\n       i.quantity, i.retail_price, i.expiry_date\nFROM inventory i\nJOIN pharmacy a ON a.pharmacy_id = i.pharmacy_id\nJOIN product p ON p.product_id = i.product_id\nWHERE a.city LIKE %s\n  AND i.retail_price BETWEEN %s AND %s\n  AND i.expiry_date BETWEEN %s AND %s\nORDER BY i.expiry_date, i.pharmacy_id, i.product_id\nLIMIT 25;\n', 3: '-- Parameters: chain LIKE pattern, minimum/maximum quantity, minimum number of lots.\nSELECT ch.chain_name, a.pharmacy_name, count(*) AS lot_count,\n       sum(i.quantity) AS total_quantity,\n       round(sum(i.quantity * i.retail_price), 2) AS total_value\nFROM pharmacy_chain ch\nJOIN pharmacy a ON a.chain_id = ch.chain_id\nJOIN inventory i ON i.pharmacy_id = a.pharmacy_id\nWHERE ch.chain_name LIKE %s AND i.quantity BETWEEN %s AND %s\nGROUP BY ch.chain_id, ch.chain_name, a.pharmacy_id, a.pharmacy_name\nHAVING count(*) >= %s\nORDER BY lot_count DESC, a.pharmacy_id\nLIMIT 25;\n'}
