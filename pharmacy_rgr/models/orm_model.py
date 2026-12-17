"""SQLAlchemy implementation of the existing RGR Model contract."""
from time import perf_counter

from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from models.database_model import AppError, PharmacyModel, friendly_error
from models.orm_entities import (
    Category, Inventory, Manufacturer, Pharmacy, PharmacyChain, Product,
)

ENTITIES = {cls.__tablename__: cls for cls in (
    PharmacyChain, Pharmacy, Category, Manufacturer, Product, Inventory,
)}


class OrmDatabaseModel(PharmacyModel):
    """Same arguments, row dictionaries, timings and AppError as SQL Model.

    Metadata, server-side generation and execute() reuse the SQL implementation;
    CRUD and all three application searches use ORM expressions and Session.
    """

    def __init__(self, settings):
        self.engine = create_engine(URL.create(
            "postgresql+psycopg", username=settings.get("user"),
            password=settings.get("password"), host=settings.get("host", "localhost"),
            port=int(settings.get("port", 5432)), database=settings.get("dbname"),
        ), connect_args={"connect_timeout": settings.get("connect_timeout", 5)})
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        try:
            super().__init__(settings)
        except AppError:
            self.engine.dispose()
            raise

    def close(self):
        super().close()
        self.engine.dispose()

    def _run(self, operation):
        started = perf_counter()
        with self.SessionLocal() as session:
            try:
                rows = operation(session)
                session.commit()
            except SQLAlchemyError as error:
                session.rollback()
                original = getattr(error, "orig", None)
                message = (friendly_error(original) if hasattr(original, "sqlstate")
                           else "Операцію ORM не виконано. Перевірте дані та підключення.")
                raise AppError(message) from None
        return rows, (perf_counter() - started) * 1000, len(rows)

    @staticmethod
    def _row(obj):
        return {column.name: getattr(obj, column.name) for column in obj.__table__.columns}

    def _identity(self, table, key):
        self._key(table, key)  # validates all components using the original contract
        return tuple(key[column.name] for column in ENTITIES[table].__table__.primary_key)

    def browse(self, table, page=1, size=20):
        self.metadata(table)
        if page < 1 or not 1 <= size <= 100:
            raise AppError("Неправильні параметри сторінки.")
        cls = ENTITIES[table]
        statement = select(cls).order_by(*cls.__table__.primary_key).limit(size).offset((page - 1) * size)
        return self._run(lambda session: [self._row(obj) for obj in session.scalars(statement)])

    def insert(self, table, values):
        self._validated(table, values)

        def operation(session):
            obj = ENTITIES[table](**values)
            session.add(obj)
            session.flush()
            session.refresh(obj)  # includes changes made by BEFORE INSERT
            return [self._row(obj)]

        return self._run(operation)

    def update(self, table, key, values):
        self._validated(table, values)
        identity = self._identity(table, key)

        def operation(session):
            obj = session.get(ENTITIES[table], identity)
            if obj is None:
                return []
            for name, value in values.items():
                setattr(obj, name, value)
            session.flush()
            session.refresh(obj)
            return [self._row(obj)]

        return self._run(operation)

    def delete(self, table, key):
        identity = self._identity(table, key)

        def operation(session):
            obj = session.get(ENTITIES[table], identity)
            if obj is None:
                return []
            row = self._row(obj)
            session.delete(obj)
            session.flush()
            return [row]

        return self._run(operation)

    def search(self, number, params):
        if number == 1:
            pattern, prescription = params
            statement = (
                select(Product.product_id, Product.product_name, Product.dosage_form,
                       Category.category_name, Manufacturer.manufacturer_name,
                       Product.prescription_required)
                .join(Product.category).join(Product.manufacturer)
                .where(Product.product_name.like(pattern),
                       Product.prescription_required == prescription)
                .order_by(Product.product_id).limit(25)
            )
        elif number == 2:
            city, lo_price, hi_price, lo_date, hi_date = params
            statement = (
                select(Pharmacy.pharmacy_name, Pharmacy.city, Product.product_name,
                       Inventory.quantity, Inventory.retail_price, Inventory.expiry_date)
                .select_from(Inventory).join(Inventory.pharmacy).join(Inventory.product)
                .where(Pharmacy.city.like(city),
                       Inventory.retail_price.between(lo_price, hi_price),
                       Inventory.expiry_date.between(lo_date, hi_date))
                .order_by(Inventory.expiry_date, Inventory.pharmacy_id, Inventory.product_id)
                .limit(25)
            )
        elif number == 3:
            chain, lo, hi, lots = params
            statement = (
                select(PharmacyChain.chain_name, Pharmacy.pharmacy_name,
                       func.count().label("lot_count"),
                       func.sum(Inventory.quantity).label("total_quantity"),
                       func.round(func.sum(Inventory.quantity * Inventory.retail_price), 2)
                       .label("total_value"))
                .select_from(PharmacyChain).join(PharmacyChain.pharmacies)
                .join(Pharmacy.inventory)
                .where(PharmacyChain.chain_name.like(chain), Inventory.quantity.between(lo, hi))
                .group_by(PharmacyChain.chain_id, PharmacyChain.chain_name,
                          Pharmacy.pharmacy_id, Pharmacy.pharmacy_name)
                .having(func.count() >= lots)
                .order_by(func.count().desc(), Pharmacy.pharmacy_id).limit(25)
            )
        else:
            raise AppError("Невідомий пошуковий запит.")
        return self._run(lambda session: [dict(row) for row in session.execute(statement).mappings()])
