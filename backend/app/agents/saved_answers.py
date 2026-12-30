"""Checked answers to common questions, so the app answers them at once and without using the free AI limit.

The file is made on the test app (/api/dev/make-saved-answers), read by a person, and stored in the repo.
Questions that people type are never saved here.
"""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

FILE = Path(__file__).resolve().parent.parent.parent / "corpus" / "saved_answers.json"


def key(question: str, jurisdiction: Optional[str]) -> str:
    words = re.sub(r"[^\w\u0900-\u097F()%.]+", " ", question.lower()).strip(" .")
    return f"{(jurisdiction or '').upper()}|{words}"


@lru_cache(maxsize=1)
def load() -> Dict[str, Dict[str, Any]]:
    if not FILE.exists():
        return {}
    return {key(a["question"], a["jurisdiction"]): a for a in json.loads(FILE.read_text(encoding="utf-8"))}


def find(question: str, jurisdiction: Optional[str]) -> Optional[Dict[str, Any]]:
    """{'question', 'jurisdiction', 'note', 'findings': {'IN': [...]}} for exactly this question, or None."""
    return load().get(key(question, jurisdiction))
