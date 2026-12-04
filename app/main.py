import functools

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse

from app import repository, triage, triage_repository
from app.config import settings
from app.context import ContextProvider, DbContextProvider
from app.db import get_connection, get_db
from app.embeddings import EmbeddingError
from app.llm import LLMClient, LLMError, OllamaClient
from app.schemas import ExceptionIn, ExceptionOut, FeedbackIn, FeedbackOut, TriageOut
from app.strategies import build_strategy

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
    return repository.list_exceptions(conn, robot_name, limit)


# --- Triage -----------------------------------------------------------------------------------------
# The LLM client and the context provider are dependencies so tests can replace them with fakes


@functools.cache
def get_llm() -> LLMClient:
    return OllamaClient()


def get_context(conn: psycopg.Connection = Depends(get_db)) -> ContextProvider:
    return DbContextProvider(conn)


def get_strategy(
    llm: LLMClient = Depends(get_llm), context: ContextProvider = Depends(get_context)
) -> triage.TriageStrategy:
    return build_strategy(settings.triage_strategy, llm, context, settings.triage_prompt_version)


@app.post(
    "/triage",
    response_model=TriageOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "Stored decision replayed for the same Idempotency-Key"}},
)
def create_triage(
    payload: ExceptionIn,
    response: Response,
    idempotency_key: str | None = Header(default=None, min_length=1, max_length=200),
    conn: psycopg.Connection = Depends(get_db),
    llm: LLMClient = Depends(get_llm),
    strategy: triage.TriageStrategy = Depends(get_strategy),
):
    try:
        out = triage.triage(
            conn, payload, strategy,
            prompt_version=settings.triage_prompt_version, model=llm.model,
            threshold=settings.triage_confidence_threshold, idempotency_key=idempotency_key,
        )
    except triage.IdempotencyConflictError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LLMError as exc:
        # The caller (UiPath) retries with the same key or escalates to a human
        raise HTTPException(status_code=502, detail=f"LLM unavailable or invalid answer: {exc}") from exc
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail=f"Retrieval unavailable: {exc}") from exc
    if out.replayed:
        response.status_code = status.HTTP_200_OK
    return out


@app.get("/triage/{triage_id}", response_model=TriageOut)
def read_triage(triage_id: int, conn: psycopg.Connection = Depends(get_db)):
    try:
        return triage_repository.to_out(triage_repository.get_decision(conn, triage_id))
    except triage_repository.TriageNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/triage/{triage_id}/feedback", response_model=FeedbackOut)
def create_feedback(triage_id: int, payload: FeedbackIn, conn: psycopg.Connection = Depends(get_db)):
    try:
        proposal = triage_repository.to_out(triage_repository.get_decision(conn, triage_id))
        human = payload.model_dump()
        if payload.approved:
            # Approved without corrections: the final decision is the proposal
            human["final_category"] = payload.final_category or proposal.category
            human["final_action"] = payload.final_action or proposal.action
        decision, decided_at = triage_repository.record_feedback(conn, triage_id, human)
    except triage_repository.TriageNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except triage_repository.FeedbackAlreadyRecordedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return FeedbackOut(triage_id=triage_id, human_decision=decision, human_decided_at=decided_at)
