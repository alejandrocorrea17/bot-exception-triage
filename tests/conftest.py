import functools

import httpx
import pytest

from app.config import settings


@functools.cache
def _ollama_available() -> bool:
    try:
        return httpx.get(f"{settings.ollama_url}/api/tags", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


def pytest_collection_modifyitems(config, items):
    # Tests marked "ollama" need the local server; skip them (with a visible reason) when it is down.
    # Deselect them entirely with: -m "not ollama"
    skip = pytest.mark.skip(reason=f"Ollama not reachable at {settings.ollama_url}")
    for item in items:
        if "ollama" in item.keywords and not _ollama_available():
            item.add_marker(skip)
