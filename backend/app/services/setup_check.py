"""Tests each outside service with a tiny request. Reports only pass or fail, never a key."""

import os
from typing import Callable, Dict

import requests

from app.rag import vector_store
from app.services import embeddings
from app.services.bhashini import BhashiniService


def _model_list(name: str, url: str) -> Callable[[], str]:
    def check() -> str:
        key = os.getenv(name, "").strip()
        if not key:
            return "not set"
        response = requests.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=15)
        return "working" if response.status_code == 200 else f"failed: HTTP {response.status_code}"
    return check


def _nvidia() -> str:
    # NVIDIA lists models without a key, so only a real request proves that the key works.
    key = os.getenv("NVIDIA_API_KEY", "").strip()
    if not key:
        return "not set"
    response = requests.post(
        "https://integrate.api.nvidia.com/v1/chat/completions", headers={"Authorization": f"Bearer {key}"},
        json={"model": "nvidia/nemotron-3.5-lightning-30b-a3b", "max_tokens": 1,
              "messages": [{"role": "user", "content": "Hi"}]}, timeout=30)
    return "working" if response.status_code == 200 else f"failed: HTTP {response.status_code}"


def _cloudflare() -> str:
    if not embeddings.configured():
        return "not set"
    return "working" if len(embeddings.embed(["test"])[0]) == 1024 else "failed: wrong vector size"


def _supabase() -> str:
    if not vector_store.configured():
        return "not set"
    return f"working: {len(vector_store.stored_hashes())} rules stored"


def _bhashini() -> str:
    missing = [n for n in ("BHASHINI_USER_ID", "BHASHINI_ULCA_API_KEY") if not os.getenv(n, "").strip()]
    if missing:
        return f"not set: {', '.join(missing)}"
    text, translated = BhashiniService().translate("Please check the form before you apply.", "hi")
    return f"working: {text}" if translated else "failed: Bhashini did not return a translation"


CHECKS: Dict[str, Callable[[], str]] = {
    "bhashini": _bhashini,
    "cloudflare": _cloudflare,
    "groq": _model_list("GROQ_API_KEY", "https://api.groq.com/openai/v1/models"),
    "nvidia": _nvidia,
    "supabase": _supabase,
}


def run() -> Dict[str, str]:
    results = {}
    for name, check in CHECKS.items():
        try:
            results[name] = check()
        except (embeddings.EmbeddingError, vector_store.StoreError) as error:
            results[name] = f"failed: {error}"
        except requests.RequestException as error:
            results[name] = f"failed: {type(error).__name__}"
    return results
