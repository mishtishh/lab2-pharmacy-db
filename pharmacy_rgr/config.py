"""Local .env configuration; no credentials are stored in the repository."""
import os
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


def connection_settings():
    password = os.getenv("DB_PASSWORD")
    if password is None:
        password = getpass("Пароль PostgreSQL (не відображається): ")
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "pharmacy_network"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": password,
        "connect_timeout": 5,
    }
