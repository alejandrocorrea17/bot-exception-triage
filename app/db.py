from collections.abc import Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import settings

# Fail fast instead of hanging when the database is down or the host does not resolve as expected
CONNECT_TIMEOUT_SECONDS = 5


def get_connection() -> psycopg.Connection:
    # dict_row: each row comes back as a dict {column: value}
    return psycopg.connect(
        settings.database_url,
        row_factory=dict_row,
        connect_timeout=CONNECT_TIMEOUT_SECONDS,
    )


def get_db() -> Iterator[psycopg.Connection]:
    # FastAPI dependency: opens the connection, hands it to the endpoint and always closes it
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()