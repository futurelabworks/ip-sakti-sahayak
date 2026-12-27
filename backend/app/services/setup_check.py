"""Tests each outside service with a tiny request. Reports only pass or fail, never a key."""

import os
from typing import Callable, Dict

import requests

from app.rag import vector_store
from app.services import embeddings, llm
from app.services.bhashini import BhashiniService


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
    service = BhashiniService()
    if not service.configured:
        return "not set: BHASHINI_INFERENCE_KEY"
    text, translated = service.translate("Please check the form before you apply.", "hi")
    return f"working: {text}" if translated else "failed: Bhashini did not return a translation"


def _groq() -> str:
    if not llm.configured():
        return "not set"
    results = []
    for model in (llm.UNDERSTAND_MODEL, llm.WRITE_MODEL, llm.CHECK_MODEL):
        try:
            llm.ask_json(model, "Answer in JSON.", "Is water wet?", llm.obj(yes={"type": "boolean"}), max_tokens=400)
            results.append(f"{model} working")
        except llm.LLMError as error:
            results.append(f"failed: {error}")
    return "; ".join(results)


CHECKS: Dict[str, Callable[[], str]] = {
    "bhashini": _bhashini,
    "cloudflare": _cloudflare,
    "groq": _groq,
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
