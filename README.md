# Bot Exception Triage

[![tests](https://github.com/alejandrocorrea17/bot-exception-triage/actions/workflows/tests.yml/badge.svg)](https://github.com/alejandrocorrea17/bot-exception-triage/actions/workflows/tests.yml)

API that receives exceptions thrown by RPA robots, stores them and classifies them into actionable categories (selector, timeout, credentials, business data, system down).

## Why

In L2 support for hundreds of production robots, most of the time on an incident goes into reading the exception and deciding what kind of failure it is and who should act. This project automates that first triage step.

The approach is to build a simple keyword-based classifier first and use it as a baseline, then measure whether a local LLM actually classifies better before trusting it.

## Architecture

```
UiPath robot ──POST /exceptions──> FastAPI ──> PostgreSQL (pgvector)
                                      │
                                      ├── rules.py   keyword baseline
                                      └── Ollama     local LLM (llama3.2:3b)
```

## Status

| Component | State |
|---|---|
| REST API to create, read and list exceptions | Done |
| PostgreSQL persistence with DB-level validation | Done |
| Rule-based classifier with parametrized tests | Done |
| Ollama connectivity check | Done |
| LLM classification | In progress |
| Accuracy comparison: rules vs LLM | Planned |
| Similar-exception search with pgvector | Planned |

## API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Returns 503 if the database is down |
| POST | `/exceptions` | Stores an exception, returns 201 |
| GET | `/exceptions/{id}` | Returns 404 if it does not exist |
| GET | `/exceptions?robot_name=&limit=` | Latest exceptions, optional filter by robot, limit 1 to 100 |

Example request:

```json
{
  "robot_name": "BOT_INVOICES_01",
  "process_name": "InvoiceProcessing",
  "exception_type": "SelectorNotFound",
  "message": "Could not find the UI element for selector <webctrl id='login' />",
  "severity": "high",
  "occurred_at": "2026-10-06T10:00:00-05:00"
}
```

## Run locally

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker, and [Ollama](https://ollama.com) for the LLM part.

```bash
cp .env.example .env          # set your own password
docker compose up -d          # PostgreSQL with pgvector
uv sync
uv run uvicorn app.main:app --reload
```

API docs at http://localhost:8000/docs

Run the tests (the database must be running):

```bash
uv run pytest
```

Check the LLM connection:

```bash
ollama pull llama3.2:3b
uv run python -m scripts.ollama_ping
```

## Design decisions

- Rule-based baseline first, so the LLM has to prove it adds value with numbers
- Local model with Ollama: robot exceptions can contain internal system data that should not leave the network
- Domain errors in the repository layer, translated to HTTP codes only in the API layer
- Severity is validated by Pydantic and again by a CHECK constraint in the database
- Parameterized SQL only, no string concatenation

## Stack

Python 3.12 · FastAPI · Pydantic · psycopg 3 · PostgreSQL 17 + pgvector · Docker Compose · Ollama · pytest · uv
