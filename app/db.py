from collections.abc import Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import settings


def get_connection() -> psycopg.Connection:
    return psycopg.connect(settings.database_url, row_factory=dict_row)


def get_db() -> Iterator[psycopg.Connection]:
    # FastAPI dependency: opens the connection, yields it to the endpoint and always closes it
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()