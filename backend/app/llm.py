"""A small OpenRouter client that asks for a JSON answer (Week 7).

It only sends and receives text. It does not decide whether the answer can
be trusted: the caller validates it (see insight_agent.py).
"""
import json
import logging

import httpx

from app.config import settings


logger = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


class LLMError(Exception):
    """The model could not be reached or did not return usable JSON."""


def ai_configured() -> bool:
    return bool(settings.openrouter_api_key and settings.openrouter_model)


def parse_json_object(text: str) -> dict:
    """Read one JSON object, even if the model wrapped it in ``` fences."""
    start, end = text.find("{"), text.rfind("}")

    if start == -1 or end < start:
        raise LLMError("The model did not return a JSON object.")

    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError("The model returned invalid JSON.") from exc

    if not isinstance(value, dict):
        raise LLMError("The model did not return a JSON object.")

    return value


# Reasoning models spend part of this budget "thinking" before they answer,
# so it is far larger than the answer itself. A cut-off answer is an error.
MAX_TOKENS = 4000


def ask_for_json(system_prompt: str, evidence: dict, max_tokens: int = MAX_TOKENS) -> dict:
    """Send the evidence as JSON and return the model's JSON object."""
    try:
        with httpx.Client(timeout=60) as client:
            response = client.post(
                OPENROUTER_URL,
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.openrouter_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": json.dumps(evidence, allow_nan=False),
                        },
                    ],
                    # Ask for JSON; parse_json_object() still checks it.
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                    "max_tokens": max_tokens,
                },
            )
            response.raise_for_status()
            choice = response.json()["choices"][0]
            content = choice["message"]["content"]
            finish_reason = choice.get("finish_reason")
    except httpx.HTTPError as exc:
        status_code = (
            exc.response.status_code
            if isinstance(exc, httpx.HTTPStatusError)
            else None
        )
        # Never log the key or the evidence.
        logger.warning(
            "OpenRouter request failed (%s, HTTP status %s).",
            type(exc).__name__,
            status_code,
        )
        raise LLMError("The AI provider request failed.") from exc
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("The AI provider returned an unexpected response.") from exc

    if finish_reason == "length":
        raise LLMError("The model's answer was cut off (token limit reached).")

    if not isinstance(content, str) or not content.strip():
        raise LLMError("The model returned an empty answer.")

    return parse_json_object(content)
