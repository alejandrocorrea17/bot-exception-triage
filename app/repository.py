import psycopg

from app.schemas import ExceptionIn


class ExceptionNotFoundError(Exception):
    """Raised when no exception exists with the requested id."""

    def __init__(self, exception_id: int):
        super().__init__(f"Exception {exception_id} not found")
        self.exception_id = exception_id


def insert_exception(conn: psycopg.Connection, data: ExceptionIn) -> dict:
    # %(name)s = parameter: psycopg sends values separately, they are never concatenated into the SQL
    row = conn.execute(
        """
        INSERT INTO bot_exceptions
            (robot_name, process_name, exception_type, message, severity, occurred_at)
        VALUES
            (%(robot_name)s, %(process_name)s, %(exception_type)s, %(message)s, %(severity)s, %(occurred_at)s)
        RETURNING id, robot_name, process_name, exception_type, message, severity, occurred_at, received_at
        """,
        data.model_dump(),
    ).fetchone()
    conn.commit()
    return row


def get_exception(conn: psycopg.Connection, exception_id: int) -> dict:
    row = conn.execute(
        """
        SELECT id, robot_name, process_name, exception_type, message, severity, occurred_at, received_at
        FROM bot_exceptions
        WHERE id = %s
        """,
        (exception_id,),
    ).fetchone()
    if row is None:
        # The repository knows nothing about HTTP: it only reports what happened
        raise ExceptionNotFoundError(exception_id)
    return row
    
def list_exceptions(conn: psycopg.Connection, robot_name: str | None, limit: int) -> list[dict]:
    sql = """
        SELECT id, robot_name, process_name, exception_type, message, severity, occurred_at, received_at
        FROM bot_exceptions
    """
    params: list = []
    if robot_name is not None:
        sql += " WHERE robot_name = %s "
        params.append(robot_name)
        pass
    sql += " ORDER BY received_at DESC LIMIT %s "
    params.append(limit)
    return conn.execute(sql, params).fetchall()