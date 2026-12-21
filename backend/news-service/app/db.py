"""
MarketLens - News & Intelligence Service Database Connection Module
Owner: Member 3 (Financial News & Market Intelligence)
"""
from collections.abc import Iterator
from contextlib import contextmanager
import os

import psycopg
from psycopg.rows import dict_row

REQUIRED_DB_ENV_VARS: tuple[str, ...] = (
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
)


def _load_db_config() -> dict[str, str | int]:
    """Load and validate required PostgreSQL connection settings from the environment."""
    values: dict[str, str] = {}
    missing: list[str] = []

    for var in REQUIRED_DB_ENV_VARS:
        value = os.getenv(var)
        if value is None or not value.strip():
            missing.append(var)
        else:
            values[var] = value.strip()

    if missing:
        missing_list = ", ".join(missing)
        raise RuntimeError(
            f"Missing required database environment variables: {missing_list}"
        )

    try:
        port = int(values["DB_PORT"])
    except ValueError as exc:
        raise RuntimeError(
            f"Invalid DB_PORT environment variable: {values['DB_PORT']!r} must be an integer"
        ) from exc

    return {
        "host": values["DB_HOST"],
        "port": port,
        "dbname": values["DB_NAME"],
        "user": values["DB_USER"],
        "password": values["DB_PASSWORD"],
    }


@contextmanager
def get_db_connection() -> Iterator[psycopg.Connection]:
    """Open a PostgreSQL connection with dict_row factory and close it safely on exit."""
    config = _load_db_config()
    conn = psycopg.connect(
        host=str(config["host"]),
        port=int(config["port"]),
        dbname=str(config["dbname"]),
        user=str(config["user"]),
        password=str(config["password"]),
        row_factory=dict_row,
    )
    try:
        yield conn
    finally:
        conn.close()


def get_db() -> Iterator[psycopg.Connection]:
    """FastAPI dependency that yields a managed PostgreSQL connection."""
    with get_db_connection() as conn:
        yield conn
