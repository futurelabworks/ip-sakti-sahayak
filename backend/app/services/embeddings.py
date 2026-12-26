"""Text embeddings from open models hosted on Cloudflare Workers AI.

BGE-M3 is open source (MIT). To host it elsewhere, replace embed() and keep the model.
"""

import os
from typing import List

import requests

SEARCH_MODEL = "@cf/baai/bge-m3"
BATCH = 20


class EmbeddingError(RuntimeError):
    """Never contains the key or the text that was sent."""


def configured() -> bool:
    return bool(os.getenv("CLOUDFLARE_ACCOUNT_ID") and os.getenv("CLOUDFLARE_API_TOKEN"))


def embed(texts: List[str], model: str = SEARCH_MODEL, timeout: float = 20) -> List[List[float]]:
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not (account and token):
        raise EmbeddingError("Cloudflare keys are not set")
    vectors: List[List[float]] = []
    for start in range(0, len(texts), BATCH):
        batch = texts[start : start + BATCH]
        try:
            response = requests.post(
                f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
                headers={"Authorization": f"Bearer {token}"}, json={"text": batch}, timeout=timeout,
            )
        except requests.RequestException as error:
            raise EmbeddingError(f"Cloudflare could not be reached ({type(error).__name__})") from None
        if response.status_code != 200:
            raise EmbeddingError(f"Cloudflare returned HTTP {response.status_code}")
        data = (response.json().get("result") or {}).get("data") or []
        if len(data) != len(batch):
            raise EmbeddingError("Cloudflare returned an unexpected answer")
        vectors.extend(data)
    return vectors
