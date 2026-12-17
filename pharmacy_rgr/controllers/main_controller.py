"""Controller: menu dispatch, validation and coordination of Model and View."""
from datetime import date
from decimal import Decimal, InvalidOperation

from models.database_model import AppError, TABLES


def convert(value, field):
    if value.upper() == "NULL":
        if not field.get("nullable"):
            raise ValueError("Це поле є обов’язковим.")
        return None
    kind = field["type"]
    if kind in ("integer", "bigint", "smallint"):
        return int(value)
    if kind in ("numeric", "decimal"):
        number = Decimal(value.replace(",", "."))
        if not number.is_finite():
            raise ValueError("Потрібне скінченне число.")
        return number
    if kind == "date":
        return date.fromisoformat(value)
    if kind == "boolean":
        if value.lower() not in ("true", "false"):
            raise ValueError("Введіть True або False.")
        return value.lower() == "true"
    if not value:
        raise ValueError("Введіть текст або NULL для необов’язкового поля.")
    if field.get("max_length") and len(value) > field["max_length"]:
        raise ValueError(f"Максимум {field['max_length']} символів.")
    return value


class PharmacyController:
    def __init__(self, model, view):
        self.model, self.view = model, view

    def typed(self, prompt, kind):
        return convert(self.view.ask(prompt), {"type": kind})

    def table(self):
        self.view.show("\n".join(f"{i}. {name}" for i, name in enumerate(TABLES, 1)))
        number = self.typed("Номер таблиці: ", "integer")
        if not 1 <= number <= len(TABLES):
            raise ValueError("Неправильний номер таблиці.")
        return TABLES[number - 1]

    def fields(self, metadata, *, update=False, keys=False):
        values = {}
        for field in metadata:
            if keys and not field["pk"]:
                continue
            if not keys and field["identity"]:
                continue
            hint = "Enter — залишити" if update else "NULL — порожнє"
            raw = self.view.ask(f"{field['name']} ({field['type']}; {hint}): ")
            if not raw and update:
                continue
            if not raw and not keys and field["default_value"] is not None:
                continue
            values[field["name"]] = convert(raw, field)
        return values

    def ordered_range(self, first_prompt, second_prompt, kind):
        lo = self.typed(first_prompt, kind)
        hi = self.typed(second_prompt, kind)
        if lo > hi:
            raise ValueError("Нижня межа перевищує верхню.")
        return lo, hi

    def action(self, choice):
        if choice in ("1", "2", "3", "4"):
            table = self.table()
            metadata = self.model.metadata(table)
            if choice == "1":
                page = self.typed("Номер сторінки (по 20 рядків): ", "integer")
                result = self.model.browse(table, page)
            elif choice == "2":
                result = self.model.insert(table, self.fields(metadata))
            else:
                self.view.show("Первинний ключ потрібного запису:")
                key = self.fields(metadata, keys=True)
                if choice == "3":
                    self.view.show("Нові значення (Enter — без змін):")
                    values = self.fields(metadata, update=True)
                    if not values:
                        self.view.show("Змін немає.")
                        return
                    result = self.model.update(table, key, values)
                else:
                    result = self.model.delete(table, key)
        elif choice == "5":
            count = self.typed("Кількість нових товарів і залишків (1..1000000): ", "integer")
            result = self.model.generate(count)
        elif choice == "6":
            pattern = self.view.ask("Шаблон назви товару LIKE (наприклад, %товар%): ")
            prescription = self.typed("Потрібен рецепт (True/False): ", "boolean")
            result = self.model.search(1, (pattern, prescription))
        elif choice == "7":
            city = self.view.ask("Шаблон міста LIKE (% — усі): ")
            prices = self.ordered_range("Ціна від: ", "Ціна до: ", "numeric")
            dates = self.ordered_range("Термін придатності від (YYYY-MM-DD): ",
                                       "Термін придатності до (YYYY-MM-DD): ", "date")
            result = self.model.search(2, (city, *prices, *dates))
        elif choice == "8":
            chain = self.view.ask("Шаблон назви мережі LIKE (% — усі): ")
            quantities = self.ordered_range("Кількість одиниць у партії від: ",
                                            "Кількість одиниць у партії до: ", "integer")
            lots = self.typed("Мінімальна кількість партій (HAVING): ", "integer")
            if lots < 0:
                raise ValueError("Кількість не може бути від’ємною.")
            result = self.model.search(3, (chain, *quantities, lots))
        else:
            raise ValueError("Оберіть пункт меню від 0 до 8.")
        self.view.result(result)

    def run(self):
        while True:
            try:
                choice = self.view.menu()
                if choice == "0":
                    return
                self.action(choice)
            except AppError as error:
                self.view.show(f"Помилка БД: {error}")
            except (ValueError, InvalidOperation, OverflowError):
                self.view.show("Некоректні дані: перевірте тип, обов’язкові поля та межі діапазону.")
            except (EOFError, KeyboardInterrupt):
                self.view.show("\nРоботу завершено.")
                return
