"""Law passages and their vectors in Supabase (PostgreSQL with pgvector).

The files in /corpus stay the source of truth. sync() copies them to the database and
embeds only the passages that changed, so the index can never fall behind the law files.
"""

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

from app.rag.corpus import load_official, load_passages
from app.services import embeddings

SAVE_BATCH = 40
PAGE = 1000  # Supabase returns at most 1,000 rows per request


class StoreError(RuntimeError):
    """Never contains the key."""


def configured() -> bool:
    return bool(os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SECRET_KEY"))


def passage_text(p: Dict[str, Any]) -> str:
    return f"{p['act_name']}, {p['provision']}: {p['title']}\n{p['content']}"


def _call(method: str, path: str, **kwargs) -> requests.Response:
    url, key = os.getenv("SUPABASE_URL", "").strip().rstrip("/"), os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not (url and key):
        raise StoreError("Supabase keys are not set")
    headers = {"apikey": key, **kwargs.pop("headers", {})}
    if key.startswith("eyJ"):  # older service_role keys also need this header
        headers["Authorization"] = f"Bearer {key}"
    try:
        response = requests.request(method, f"{url}/rest/v1/{path}", headers=headers, timeout=20, **kwargs)
    except requests.RequestException as error:
        raise StoreError(f"Supabase could not be reached ({type(error).__name__})") from None
    if response.status_code >= 300:
        raise StoreError(f"Supabase returned HTTP {response.status_code}")
    return response


def _row(p: Dict[str, Any]) -> Dict[str, Any]:
    row = {
        "id": p["chunk_id"],
        **{k: p[k] for k in ("citation_anchor", "act_name", "provision", "title", "jurisdiction", "status",
                             "last_checked", "source_url", "content", "kind")},
        "as_on": p.get("as_on"),
    }
    fingerprint = json.dumps([embeddings.SEARCH_MODEL, row], sort_keys=True, ensure_ascii=False)
    return {**row, "content_hash": hashlib.sha256(fingerprint.encode()).hexdigest()}


def stored_hashes() -> Dict[str, str]:
    found: Dict[str, str] = {}
    while True:
        rows = _call("GET", f"law_passages?select=id,content_hash&order=id&limit={PAGE}&offset={len(found)}").json()
        found.update({r["id"]: r["content_hash"] for r in rows})
        if len(rows) < PAGE:
            return found


def sync() -> Dict[str, int]:
    passages = load_passages() + load_official()
    rows = {p["chunk_id"]: _row(p) for p in passages}
    stored = stored_hashes()
    changed = [p for p in passages if stored.get(p["chunk_id"]) != rows[p["chunk_id"]]["content_hash"]]
    removed = [i for i in stored if i not in rows]

    # Each batch is saved at once, so a restart in the middle continues where it stopped.
    for start in range(0, len(changed), SAVE_BATCH):
        batch = changed[start:start + SAVE_BATCH]
        vectors = embeddings.embed([passage_text(p) for p in batch])
        now = datetime.now(timezone.utc).isoformat()
        payload = [{**rows[p["chunk_id"]], "embedding": json.dumps(v), "updated_at": now}
                   for p, v in zip(batch, vectors)]
        _call("POST", "law_passages?on_conflict=id", json=payload,
              headers={"Prefer": "resolution=merge-duplicates,return=minimal"})
    for passage_id in removed:
        _call("DELETE", "law_passages", params={"id": f"eq.{passage_id}"})
    return {"total": len(rows), "updated": len(changed), "removed": len(removed)}


def search(vector: List[float], jurisdiction: Optional[str], top_k: int) -> List[Dict[str, Any]]:
    """Returns [{'id', 'similarity'}], best first."""
    return _call("POST", "rpc/match_law_passages", json={
        "query_embedding": json.dumps(vector), "p_jurisdiction": jurisdiction, "match_count": top_k}).json()
