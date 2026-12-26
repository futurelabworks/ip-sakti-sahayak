"""Keyword search (BM25) over the law passages.

It needs no model download, works offline and always searches the current files.
search.py adds multilingual vector search beside it.
"""

import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional

from app.rag.corpus import load_official, load_passages

STOPWORDS = set(
    "a an the and or of to in on for is are be can could do does did i my me we our you your it "
    "this that what which how when where who why with by from as at if not have has need should "
    "would will under about into any than then there their they its was were".split()
)
K1, B = 1.5, 0.75


def tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9]+(?:\([a-z0-9]+\))*", text.lower())
    return [
        w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w
        for w in words
        if w not in STOPWORDS
    ]


class StatutoryRetriever:
    def __init__(self) -> None:
        self.passages = load_passages() + load_official()
        self.docs = [
            Counter(
                tokenize(
                    f"{p['act_name']} {p['provision']} {p['title']} {p['title']} {p['content']}"
                )
            )
            for p in self.passages
        ]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg_length = sum(self.lengths) / len(self.lengths)
        frequency = Counter(term for d in self.docs for term in d)
        total = len(self.docs)
        self.idf = {
            t: math.log(1 + (total - n + 0.5) / (n + 0.5)) for t, n in frequency.items()
        }

    def retrieve(
        self, query: str, jurisdiction: Optional[str] = None, top_k: int = 4
    ) -> List[Dict[str, Any]]:
        terms = tokenize(query)
        scored = []
        for passage, doc, length in zip(self.passages, self.docs, self.lengths):
            if jurisdiction and passage["jurisdiction"] != jurisdiction:
                continue
            score = sum(
                self.idf[t]
                * doc[t]
                * (K1 + 1)
                / (doc[t] + K1 * (1 - B + B * length / self.avg_length))
                for t in terms
                if t in doc
            )
            if score > 0:
                scored.append({**passage, "score": round(score, 3)})
        return sorted(scored, key=lambda p: -p["score"])[:top_k]
