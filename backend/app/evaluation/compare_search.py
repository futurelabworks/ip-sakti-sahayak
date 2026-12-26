"""Compares keyword search, a small English model, BGE-M3 and our hybrid on the same questions."""

import math
from functools import lru_cache
from typing import Any, Dict, List

from app.evaluation.search_questions import QUESTIONS
from app.rag.corpus import load_passages
from app.rag.retriever import StatutoryRetriever
from app.rag.search import CANDIDATES, merge_ranks
from app.rag.vector_store import passage_text
from app.services.embeddings import SEARCH_MODEL, embed

SMALL_MODEL = "@cf/baai/bge-small-en-v1.5"


def _similarity(a: List[float], b: List[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (math.hypot(*a) * math.hypot(*b))


@lru_cache(maxsize=1)  # one paid run per server start
def compare() -> Dict[str, Any]:
    passages, keyword = load_passages(), StatutoryRetriever()
    report: Dict[str, Any] = {"questions": len(QUESTIONS), "scores": {}, "hybrid_misses": []}
    texts = [passage_text(p) for p in passages]
    law = {m: embed(texts, m) for m in (SMALL_MODEL, SEARCH_MODEL)}

    for language, column in (("english", 1), ("hindi", 2)):
        asked = [q[column] for q in QUESTIONS]
        vectors = {m: embed(asked, m) for m in law}
        ranks: Dict[str, List[int]] = {}
        for n, (jurisdiction, *_, expected) in enumerate(QUESTIONS):
            def by_model(model: str) -> List[str]:
                pairs = [(_similarity(vectors[model][n], v), p["citation_anchor"])
                         for v, p in zip(law[model], passages) if p["jurisdiction"] == jurisdiction]
                return [anchor for _, anchor in sorted(pairs, reverse=True)]

            by_keyword = [p["citation_anchor"] for p in keyword.retrieve(asked[n], jurisdiction, CANDIDATES)]
            m3 = by_model(SEARCH_MODEL)
            results = {"keyword": by_keyword, "small English model": by_model(SMALL_MODEL), "BGE-M3": m3,
                       "hybrid": merge_ranks(by_keyword, m3[:CANDIDATES])}
            for name, found in results.items():
                rank = found.index(expected) + 1 if expected in found else 999
                ranks.setdefault(name, []).append(rank)
                if name == "hybrid" and rank > 5:
                    report["hybrid_misses"].append({"question": asked[n], "expected": expected, "first": found[:3]})
        report["scores"][language] = {
            name: {"first": sum(r == 1 for r in rs), "top_5": sum(r <= 5 for r in rs)} for name, rs in ranks.items()}
    return report
