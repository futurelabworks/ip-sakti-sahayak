"""Open models on Groq. Each job uses its own model, because Groq counts the free limits per model.

If a call fails for any reason, the app falls back to its prepared answers.
"""

import json
import logging
import os
import time
from typing import Any, Dict

import requests

logger = logging.getLogger("ip_sakti")

URL = "https://api.groq.com/openai/v1/chat/completions"
UNDERSTAND_MODEL = "openai/gpt-oss-20b"
WRITE_MODEL = "openai/gpt-oss-120b"
CHECK_MODEL = "qwen/qwen3.8-27b"  # from another maker, so it is less likely to repeat the writer's mistake


class LLMError(RuntimeError):
    """Never contains the key or the question."""


def configured() -> bool:
    return bool(os.getenv("GROQ_API_KEY", "").strip())


def ask_json(model: str, system: str, user: str, schema: Dict[str, Any], max_tokens: int = 1500,
             max_wait: float = 4) -> Dict[str, Any]:
    """Returns an answer that follows the schema. Waits once if the limit clears within max_wait seconds."""
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise LLMError("Groq key is not set")
    body: Dict[str, Any] = {
        "model": model, "temperature": 0.1, "max_completion_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
    }
    if model.startswith("openai/"):
        body["reasoning_effort"] = "low"
    for attempt in (1, 2):
        try:
            response = requests.post(URL, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=30)
        except requests.RequestException as error:
            raise LLMError(f"Groq could not be reached ({type(error).__name__})") from None
        if response.status_code == 429 and attempt == 1:
            try:
                wait = float(response.headers.get("retry-after", "999"))
            except ValueError:
                wait = 999
            if wait <= max_wait:
                time.sleep(wait + 0.5)
                continue
        break
    if response.status_code != 200:
        try:
            code = str((response.json().get("error") or {}).get("code") or "")[:60]
        except (ValueError, AttributeError):
            code = ""
        raise LLMError(f"{model}: HTTP {response.status_code} {code}".strip())
    try:
        return json.loads(response.json()["choices"][0]["message"]["content"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise LLMError(f"{model}: unreadable answer") from None


def obj(**properties: Dict[str, Any]) -> Dict[str, Any]:
    """A JSON schema object in the form that strict mode needs."""
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
