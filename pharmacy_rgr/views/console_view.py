"""View: console prompts and presentation only; no SQL or database access."""


class ConsoleView:
    def show(self, message):
        print(message)

    def ask(self, message):
        return input(message).strip()

    def menu(self):
        print("\n=== ТОВАРИ В МЕРЕЖІ АПТЕК ===")
        print("1. Перегляд таблиці\n2. Додавання\n3. Редагування\n4. Вилучення")
        print("5. SQL-генерація товарів і залишків\n6. Пошук товарів (LIKE, True/False)")
        print("7. Пошук залишків (ціна, дати, місто)\n8. Підсумки аптек (GROUP BY, HAVING)\n0. Вихід")
        return self.ask("Ваш вибір: ")

    def result(self, result):
        rows, milliseconds, count = result
        if rows:
            names = list(rows[0])
            # Bound line widths, not the result values; wrap long cell contents.
            from textwrap import wrap
            widths = [min(24, max(len(name), *(len(str(row[name])) for row in rows)))
                      for name in names]
            separator = "-+-".join("-" * width for width in widths)
            print(" | ".join(name.ljust(width) for name, width in zip(names, widths)))
            print(separator)
            for row in rows:
                cells = [wrap(str(row[name]) if row[name] is not None else "NULL", width) or [""]
                         for name, width in zip(names, widths)]
                for line in range(max(map(len, cells))):
                    print(" | ".join((cell[line] if line < len(cell) else "").ljust(width)
                                     for cell, width in zip(cells, widths)))
        else:
            print("Записів не знайдено.")
        print(f"Рядків у результаті: {max(count, 0)}. Час SQL + отримання результату/commit: {milliseconds:.2f} мс.")
