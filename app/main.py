import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import JSONResponse

from app import repository
from app.db import get_connection, get_db
from app.schemas import ExceptionIn, ExceptionOut

app = FastAPI(title="Bot Exception Triage")


@app.get("/health")
def health():
    # Own connection, not the dependency: if the database is down we want a controlled 503, not a 500
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok"}
    except psycopg.OperationalError:
        return JSONResponse(status_code=503, content={"status": "db_unavailable"})


@app.post("/exceptions", response_model=ExceptionOut, status_code=status.HTTP_201_CREATED)
def create_exception(payload: ExceptionIn, conn: psycopg.Connection = Depends(get_db)):
    return repository.insert_exception(conn, payload)


@app.get("/exceptions/{exception_id}", response_model=ExceptionOut)
def read_exception(exception_id: int, conn: psycopg.Connection = Depends(get_db)):
    try:
        return repository.get_exception(conn, exception_id)
    except repository.ExceptionNotFoundError as exc:
        # The API translates the domain error into an HTTP status code
        raise HTTPException(status_code=404, detail=str(exc)) from exc
        
        
@app.get("/exceptions", response_model=list[ExceptionOut])
def read_exceptions(
    robot_name: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    conn: psycopg.Connection = Depends(get_db),
):
    return  repository.list_exceptions(conn, robot_name, limit)