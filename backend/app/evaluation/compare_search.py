"""Tests the real search with 50 questions: keywords alone, meaning alone, and both together."""

from functools import lru_cache
from typing import Any, Dict, List

from app.evaluation.search_questions import QUESTIONS
from app.rag import vector_store
from app.rag.corpus import get_passage
from app.rag.search import CANDIDATES, HybridSearch, merge_ranks
from app.services.embeddings import embed

WEIGHTS = (0.05, 0.1, 0.25, 0.5, 1.0)


@lru_cache(maxsize=1)  # one run per server start, because it calls paid services
def compare() -> Dict[str, Any]:
    search = HybridSearch()
    report: Dict[str, Any] = {"questions": len(QUESTIONS), "passages": len(search.by_id), "scores": {}, "misses": []}
    for language, column in (("english", 1), ("hindi", 2)):
        asked = [q[column] for q in QUESTIONS]
        ranks: Dict[str, List[int]] = {}
        for (jurisdiction, *_, expected), question, vector in zip(QUESTIONS, asked, embed(asked)):
            # The summary or the law text that it explains: both are the right rule.
            right = {("summary", expected), *(("official", a) for a in get_passage(expected)["official"])}
            keyword = search.rules([p["chunk_id"] for p in search.keyword.retrieve(question, jurisdiction, CANDIDATES)])
            hits = vector_store.search(vector, jurisdiction, CANDIDATES)
            meaning = search.rules([h["id"] for h in hits if h["id"] in search.by_id])
            results = {"keyword": keyword, "meaning": meaning, "both": merge_ranks(keyword, meaning),
                       **{f"both, keyword weight {w}": merge_ranks(keyword, meaning, w) for w in WEIGHTS}}
            for name, found in results.items():
                rank = next((n for n, rule in enumerate(found, start=1) if rule in right), 999)
                ranks.setdefault(name, []).append(rank)
                if name == "both" and rank > 3:
                    report["misses"].append({"question": question, "expected": expected, "rank": rank,
                                             "first": [f"{kind}: {anchor}" for kind, anchor in found[:3]]})
        report["scores"][language] = {
            name: {f"top_{k}": sum(r <= k for r in rs) for k in (1, 3, 5)} for name, rs in ranks.items()}
    return report
