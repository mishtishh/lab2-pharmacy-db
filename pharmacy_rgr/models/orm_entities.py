"""SQLAlchemy 2.x mapping for the Lab 1 pharmacy database."""
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, Identity, ForeignKey, Integer, Numeric, String,
    Text, UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class PharmacyChain(Base):
    __tablename__ = "pharmacy_chain"
    chain_id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    chain_name: Mapped[str] = mapped_column(String(120), unique=True)
    headquarters_city: Mapped[str] = mapped_column(String(80))
    pharmacies: Mapped[list["Pharmacy"]] = relationship(passive_deletes="all", back_populates="chain")


class Pharmacy(Base):
    __tablename__ = "pharmacy"
    pharmacy_id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    chain_id: Mapped[int] = mapped_column(ForeignKey("pharmacy_chain.chain_id"))
    pharmacy_name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80))
    street_address: Mapped[str] = mapped_column(String(180))
    phone: Mapped[str] = mapped_column(String(25), unique=True)
    chain: Mapped[PharmacyChain] = relationship(passive_deletes="all", back_populates="pharmacies")
    inventory: Mapped[list["Inventory"]] = relationship(passive_deletes="all", back_populates="pharmacy")


class Category(Base):
    __tablename__ = "category"
    category_id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    category_name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    products: Mapped[list["Product"]] = relationship(passive_deletes="all", back_populates="category")


class Manufacturer(Base):
    __tablename__ = "manufacturer"
    manufacturer_id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    manufacturer_name: Mapped[str] = mapped_column(String(150), unique=True)
    country: Mapped[str] = mapped_column(String(80))
    products: Mapped[list["Product"]] = relationship(passive_deletes="all", back_populates="manufacturer")


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (
        UniqueConstraint("manufacturer_id", "product_name", "dosage_form"),
    )
    product_id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("category.category_id"))
    manufacturer_id: Mapped[int] = mapped_column(
        ForeignKey("manufacturer.manufacturer_id")
    )
    product_name: Mapped[str] = mapped_column(String(160))
    dosage_form: Mapped[str] = mapped_column(String(60))
    prescription_required: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[Category] = relationship(passive_deletes="all", back_populates="products")
    manufacturer: Mapped[Manufacturer] = relationship(passive_deletes="all", back_populates="products")
    inventory: Mapped[list["Inventory"]] = relationship(passive_deletes="all", back_populates="product")


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("quantity >= 0"),
        CheckConstraint("retail_price >= 0"),
    )
    pharmacy_id: Mapped[int] = mapped_column(
        ForeignKey("pharmacy.pharmacy_id"), primary_key=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("product.product_id"), primary_key=True
    )
    expiry_date: Mapped[date] = mapped_column(Date, primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    retail_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    pharmacy: Mapped[Pharmacy] = relationship(passive_deletes="all", back_populates="inventory")
    product: Mapped[Product] = relationship(passive_deletes="all", back_populates="inventory")
