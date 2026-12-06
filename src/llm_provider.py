import os
from typing import TypeVar
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

load_dotenv()

T = TypeVar("T", bound=BaseModel)

# Centralized model constants so swaps happen in one place
FAST_MODEL = "gemini-3.5-flash-lite"
REASONING_MODEL = "gemini-3.8-flash"


def _load_api_keys(override_key: str | None = None) -> list[str]:
    """Loads either an explicit key or the comma-separated key pool from .env."""
    if override_key and override_key.strip():
        return [override_key.strip()]

    pool = os.getenv("GEMINI_API_KEYS", "")
    keys = [k.strip() for k in pool.split(",") if k.strip()]

    single_key = os.getenv("GEMINI_API_KEY", "").strip()
    if single_key and single_key not in keys:
        keys.insert(0, single_key)

    if not keys:
        raise RuntimeError("Missing GEMINI_API_KEY or GEMINI_API_KEYS in .env")
    return keys


def generate_structured(
    prompt: str,
    schema: type[T],
    model: str = FAST_MODEL,
    temperature: float = 0.1,
    api_key: str | None = None,
) -> T:
    """
    Calls Gemini with Structured Outputs and rotates keys automatically on 429 quota errors.
    """
    keys = _load_api_keys(api_key)
    last_error: Exception | None = None

    for key in keys:
        client = genai.Client(api_key=key)
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=temperature,
                ),
            )
            if response.parsed is None:
                return schema.model_validate_json(response.text)
            return response.parsed

        except errors.APIError as e:
            last_error = e
            # Rotate to the next key if rate-limited (429); otherwise raise immediately
            if e.code == 429:
                continue
            raise

    raise RuntimeError(f"All configured Gemini API keys hit quota limits. Last error: {last_error}")