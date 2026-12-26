"""Hybrid search: keyword search and BGE-M3 vector search, merged by rank.

If the vector side is not set up or fails, keyword search answers alone.
"""

import logging
import threading
import time
from typing import Any, Dict, List, Optional

from app.rag import vector_store
from app.rag.retriever import StatutoryRetriever
from app.services import embeddings

logger = logging.getLogger("ip_sakti")
RANK_CONSTANT = 60  # standard value for reciprocal rank fusion
CANDIDATES = 10
RETRY_AFTER = 60  # seconds without vector search after a failure, so users don't wait on every question


def merge_ranks(*rankings: List[str]) -> List[str]:
    scores: Dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0) + 1 / (RANK_CONSTANT + rank)
    return sorted(scores, key=lambda item: -scores[item])


class HybridSearch:
    def __init__(self) -> None:
        self.keyword = StatutoryRetriever()
        self.by_id = {p["chunk_id"]: p for p in self.keyword.passages}
        self.ready = False
        self.status = "keyword only"
        self.paused_until = 0.0

    def start(self) -> None:
        """Syncs the law files in the background, so the server starts at once."""
        if embeddings.configured() and vector_store.configured():
            threading.Thread(target=self.sync, daemon=True).start()

    def sync(self) -> None:
        try:
            result = vector_store.sync()
            self.ready, self.status = True, "keyword and vector"
            logger.info("Law database synced: %s", result)
        except (vector_store.StoreError, embeddings.EmbeddingError) as error:
            self.status = f"keyword only: {error}"
            logger.warning("Vector search is off: %s", error)

    def _vector_ids(self, query: str, jurisdiction: Optional[str]) -> List[str]:
        if not self.ready or time.monotonic() < self.paused_until:
            return []
        try:
            vector = embeddings.embed([query], timeout=6)[0]
            hits = vector_store.search(vector, jurisdiction, CANDIDATES)
            return [h["id"] for h in hits if h["id"] in self.by_id]
        except (vector_store.StoreError, embeddings.EmbeddingError) as error:
            self.paused_until = time.monotonic() + RETRY_AFTER
            logger.warning("Vector search failed, using keywords: %s", error)
            return []

    def retrieve(self, query: str, jurisdiction: Optional[str] = None, top_k: int = 4) -> List[Dict[str, Any]]:
        keyword_ids = [p["chunk_id"] for p in self.keyword.retrieve(query, jurisdiction, CANDIDATES)]
        merged = merge_ranks(keyword_ids, self._vector_ids(query, jurisdiction))
        return [self.by_id[i] for i in merged[:top_k]]
