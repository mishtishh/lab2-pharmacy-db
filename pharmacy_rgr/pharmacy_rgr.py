from config import connection_settings
from controllers.main_controller import PharmacyController
from models.database_model import AppError, PharmacyModel
from models.orm_model import OrmDatabaseModel
from views.console_view import ConsoleView


def main():
    print("Оберіть режим роботи з БД:")
    print("1 - SQL (psycopg)")
    print("2 - ORM (SQLAlchemy)")
    choice = input("Ваш вибір (1 або 2): ").strip()
    if choice not in ("1", "2"):
        print("Неправильний режим.")
        return
    model = None
    try:
        settings = connection_settings()
        model = OrmDatabaseModel(settings) if choice == "2" else PharmacyModel(settings)
        PharmacyController(model, ConsoleView()).run()
    except AppError as error:
        print(f"Помилка БД: {error}")
    except (EOFError, KeyboardInterrupt):
        print("\nРоботу завершено.")
    finally:
        if model is not None:
            model.close()


if __name__ == "__main__":
    main()
