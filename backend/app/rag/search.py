"""Hybrid search: keyword search and BGE-M3 vector search, merged by rank.

If the vector side is not set up or fails, keyword search answers alone.

Both sides search our summaries and the official law text. Results are then grouped by rule: a hit on the
law text counts for the summary that explains it, so each rule appears once.
"""

import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from app.rag import vector_store
from app.rag.corpus import get_official, get_passage
from app.rag.retriever import StatutoryRetriever
from app.services import embeddings

logger = logging.getLogger("ip_sakti")
RANK_CONSTANT = 60  # standard value for reciprocal rank fusion
CANDIDATES = 30  # passages per side, before they are grouped by rule
# With full laws loaded, common words match many sections, so keywords count less than meaning.
# Measured with /api/dev/compare-search.
KEYWORD_WEIGHT = 0.1
Rule = Tuple[str, str]  # (kind, citation anchor)
RETRY_AFTER = 60  # seconds without vector search after a failure, so users don't wait on every question


def merge_ranks(keyword: List[Any], meaning: List[Any], keyword_weight: float = KEYWORD_WEIGHT) -> List[Any]:
    scores: Dict[Any, float] = {}
    for ranking, weight in ((keyword, keyword_weight), (meaning, 1.0)):
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0) + weight / (RANK_CONSTANT + rank)
    return sorted(scores, key=lambda item: -scores[item])


class HybridSearch:
    def __init__(self) -> None:
        self.keyword = StatutoryRetriever()
        self.by_id = {p["chunk_id"]: p for p in self.keyword.passages}
        explained: Dict[str, List[str]] = {}
        for p in self.keyword.passages:
            for anchor in p.get("official", []):
                explained.setdefault(anchor, []).append(p["chunk_id"])
        # Law text explained by exactly one summary is grouped with it.
        self.rule = {p["chunk_id"]: ("summary", p["citation_anchor"]) for p in self.keyword.passages if p["kind"] == "summary"}
        for p in self.keyword.passages:
            if p["kind"] == "official":
                summaries = explained.get(p["citation_anchor"], [])
                self.rule[p["chunk_id"]] = (self.rule[summaries[0]] if len(summaries) == 1
                                            else ("official", p["citation_anchor"]))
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

    def rules(self, passage_ids: List[str]) -> List[Rule]:
        return list(dict.fromkeys(self.rule[i] for i in passage_ids))

    def passages(self, queries: List[str], jurisdiction: str, top_k: int = 8) -> List[Dict[str, Any]]:
        """The best single passages (parts of sections) for several phrasings of one question, for the answer writer."""
        scores: Dict[str, float] = {}
        for query in dict.fromkeys(q for q in queries if q):
            keyword_ids = [p["chunk_id"] for p in self.keyword.retrieve(query, jurisdiction, CANDIDATES)]
            for rank, item in enumerate(merge_ranks(keyword_ids, self._vector_ids(query, jurisdiction))[:CANDIDATES], start=1):
                scores[item] = scores.get(item, 0) + 1 / (RANK_CONSTANT + rank)
        return [self.by_id[i] for i in sorted(scores, key=lambda i: -scores[i])[:top_k]]

    def retrieve(self, query: str, jurisdiction: Optional[str] = None, top_k: int = 4) -> List[Dict[str, Any]]:
        keyword_ids = [p["chunk_id"] for p in self.keyword.retrieve(query, jurisdiction, CANDIDATES)]
        merged = merge_ranks(self.rules(keyword_ids), self.rules(self._vector_ids(query, jurisdiction)))
        return [get_passage(anchor) if kind == "summary" else get_official(anchor) for kind, anchor in merged[:top_k]]
