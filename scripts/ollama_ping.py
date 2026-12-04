import sys
import time

import httpx

from app.config import settings


def ask_ollama(prompt: str, timeout_seconds: float = 60.0) -> str:
    # stream False: Ollama returns the full answer in a single JSON object
    response = httpx.post(
        f"{settings.ollama_url}/api/generate",
        json={"model": settings.ollama_model, "prompt": prompt, "stream": False},
        timeout=timeout_seconds,
    )
    # Turn 4xx and 5xx responses into an exception instead of continuing with invalid data
    response.raise_for_status()
    return response.json()["response"]


def main() -> int:
    prompt = "Classify this RPA error in one word: Selector not found on login page"
    start = time.perf_counter()  # high-resolution clock for measuring durations
    try:
        answer = ask_ollama(prompt)
    except httpx.ConnectError:
        print(f"Could not connect to Ollama at {settings.ollama_url}. Is it running?")
        return 1
    except httpx.TimeoutException:
        print("Ollama did not respond in time.")
        return 1
    except httpx.HTTPStatusError as exc:
        print(f"Ollama returned {exc.response.status_code}: {exc.response.text}")
        return 1
    elapsed = time.perf_counter() - start
    print(f"Model: {settings.ollama_model}")
    print(f"Answer: {answer.strip()}")
    print(f"Elapsed: {elapsed:.2f} s")
    return 0


if __name__ == "__main__":
    # The exit code tells the caller whether the script succeeded (0) or failed (1)
    sys.exit(main())