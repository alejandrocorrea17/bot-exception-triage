import pytest

from app.config import Settings


@pytest.mark.parametrize(
    "raw",
    ["http://127.0.0.1:11434", "http://127.0.0.1:11434/", " http://127.0.0.1:11434/ "],
)
def test_ollama_url_is_normalized(raw: str) -> None:
    settings = Settings(database_url="postgresql://u:p@127.0.0.1:5432/db", ollama_url=raw)
    assert settings.ollama_url == "http://127.0.0.1:11434"
