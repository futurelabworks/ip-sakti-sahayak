"""Loads the law files in /corpus and splits them into one passage per provision.

The markdown files are the only source of truth. Nothing is cached on disk, so a
corrected file takes effect the next time the server starts.

There are two kinds of passage:
    summary   our short explanation, from the markdown files. Answers cite these.
    official  the text of the law itself, from corpus/official (made by tools/extract_laws.py).

A file's front matter gives its default status, check date and source. A section
can override them with its own lines:
    Law: Drugs Rules 1945      (when the section belongs to a different law)
    Status: replaced
    Official: Patents Act 1970, Section 3(p); ...   (the law text that this section explains)
    Checked: 2026-12-26 https://official-source.example
"""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent.parent
CORPUS_DIR = BASE_DIR / "corpus"

STATUSES = {"in_force", "replaced", "not_in_force"}


def _split_front_matter(raw: str) -> tuple[Dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw
    _, head, body = raw.split("---", 2)
    meta = {}
    for line in head.strip().splitlines():
        key, sep, value = line.partition(":")
        if sep:
            meta[key.strip()] = value.strip()
    return meta, body.strip()


def _split_heading(heading: str) -> tuple[str, str]:
    """'Section 6: Patents' and 'Section 3(p) - Bar' both become (provision, title)."""
    parts = re.split(r":\s+|\s+-\s+", heading, maxsplit=1)
    return parts[0].strip(), (parts[1].strip() if len(parts) > 1 else parts[0].strip())


def _load_file(path: Path) -> List[Dict[str, Any]]:
    meta, body = _split_front_matter(path.read_text(encoding="utf-8"))
    passages = []
    for block in re.split(r"^##\s+", body, flags=re.MULTILINE)[1:]:
        heading, _, text = block.partition("\n")
        provision, title = _split_heading(heading.strip())
        status = meta.get("status", "in_force")
        law = meta["citation_anchor"]
        checked = meta.get("last_checked")
        source_url = meta.get("source_url")

        lines, official = [], []
        for line in text.strip().splitlines():
            if m := re.match(r"Law:\s*(.+?)\s*$", line):
                law = m.group(1)
            elif m := re.match(r"Status:\s*(\w+)\s*$", line):
                status = m.group(1)
            elif m := re.match(r"Checked:\s*(\S+)\s+(\S+)\s*$", line):
                checked, source_url = m.groups()
            elif m := re.match(r"Official:\s*(.+?)\s*$", line):
                official = [name.strip() for name in m.group(1).split(";")]
            else:
                lines.append(line)

        if status not in STATUSES:
            raise ValueError(f"{path.name}: unknown status '{status}' in '{provision}'")

        slug = re.sub(r"\W+", "_", provision).strip("_")
        passages.append(
            {
                "kind": "summary",
                "official": official,
                "chunk_id": f"{meta['doc_id']}_{slug}",
                "citation_anchor": f"{law}, {provision}",
                "provision": provision,
                "title": title,
                "act_name": meta["act_name"],
                "jurisdiction": meta["jurisdiction"],
                "regime": meta.get("regime", ""),
                "status": status,
                "last_checked": checked,
                "source_url": source_url,
                "content": "\n".join(lines).strip(),
            }
        )
    return passages


@lru_cache(maxsize=1)
def load_passages() -> tuple:
    passages: List[Dict[str, Any]] = []
    for path in sorted(CORPUS_DIR.rglob("*.md")):
        passages.extend(_load_file(path))
    anchors = [p["citation_anchor"] for p in passages]
    duplicates = {a for a in anchors if anchors.count(a) > 1}
    if duplicates:
        raise ValueError(f"Duplicate citation anchors in corpus: {duplicates}")
    return tuple(passages)


@lru_cache(maxsize=1)
def load_official() -> tuple:
    """Every part of every section. Long sections have several parts, so that search stays precise."""
    passages = []
    for path in sorted((CORPUS_DIR / "official").glob("*.json")):
        for e in json.loads(path.read_text(encoding="utf-8")):
            passages.append({
                **{k: e[k] for k in ("act_name", "provision", "title", "jurisdiction", "status", "source_url", "as_on")},
                "kind": "official", "chunk_id": e["id"], "citation_anchor": f"{e['act_name']}, {e['provision']}",
                "regime": "", "last_checked": None, "content": e["text"],
            })
    return tuple(passages)


@lru_cache(maxsize=1)
def _official_by_anchor() -> Dict[str, Dict[str, Any]]:
    sections: Dict[str, Dict[str, Any]] = {}
    for p in load_official():
        if p["citation_anchor"] in sections:
            sections[p["citation_anchor"]]["content"] += "\n" + p["content"]
        else:
            sections[p["citation_anchor"]] = dict(p)
    return sections


def get_official(anchor: str) -> Optional[Dict[str, Any]]:
    """A whole section of a law, with its parts joined."""
    return _official_by_anchor().get(anchor)


def with_official_text(passage: Dict[str, Any]) -> Dict[str, Any]:
    """Adds the law text that a summary explains, for the source panel."""
    sections = [get_official(a) for a in passage.get("official", [])]
    return {**passage, "official": [
        {k: s[k] for k in ("citation_anchor", "title", "as_on", "source_url", "content")} for s in sections if s]}


def get_passage(anchor: str) -> Optional[Dict[str, Any]]:
    return next((p for p in load_passages() if p["citation_anchor"] == anchor), None)


PROVISION_RE = re.compile(
    r"\b(section|sec\.?|form|rule|regulation|article|art\.?)\s*"
    r"([0-9]+[A-Za-z]{0,2}(?:\s*\([0-9A-Za-z]+\))*|I{1,3}|IV)(?![A-Za-z0-9])",
    re.IGNORECASE,
)


def named_provisions(text: str) -> List[str]:
    """Provisions the user names, such as 'Section 3(p)' or 'Form III'."""
    kinds = {"sec": "Section", "sec.": "Section", "art": "Article", "art.": "Article"}
    found = []
    for kind, number in PROVISION_RE.findall(text):
        kind = kinds.get(kind.lower(), kind.capitalize())
        number = re.sub(r"\s+", "", number)
        number = number.upper() if re.fullmatch(r"[ivIV]+", number) else number
        found.append(f"{kind} {number}")
    return list(dict.fromkeys(found))


# How people name each law. The first match decides, so the Rules come before the Act of the same name.
LAW_NAMES = [
    (r"patents? rules?", "Patents Rules"), (r"patents? act", "Patents Act"),
    (r"(biological diversity|biodiversity) rules?", "Biological Diversity Rules"),
    (r"(biological diversity|biodiversity) act|\bbda\b", "Biological Diversity Act"),
    (r"abs regulations?|benefit[- ]sharing regulations?", "ABS Regulations"),
    (r"magic remedies|\b1954\b", "Drugs and Magic Remedies Act"),
    (r"drugs (and|&) cosmetics (act|rules?)", "Drugs"), (r"drugs rules?", "Drugs Rules"),
    (r"a+ha+ra?|fssai", "FSSAI"), (r"gratk|wipo", "WIPO"), (r"nagoya", "Nagoya"), (r"trips", "TRIPS"),
]


def named_law(text: str) -> Optional[str]:
    """The law a question names, as the start of its citation: 'Section 25 of the Patents Act' -> 'Patents Act'."""
    return next((start for pattern, start in LAW_NAMES if re.search(pattern, text, re.IGNORECASE)), None)


def find_provision(name: str, question: str = "") -> List[Dict[str, Any]]:
    """Our summaries first, then the full law text. If the question names a law, only that law counts.

    Exact provision first; then its parent, so 'Section 6(1A)' finds 'Section 6'.
    """
    law = named_law(question) or ""

    def matches(target: str) -> List[Dict[str, Any]]:
        pattern = re.compile(rf"(?<!\w){re.escape(target)}(?![\w(])", re.IGNORECASE)
        return [
            p
            for p in load_passages()
            if p["citation_anchor"].startswith(law)
            and (pattern.search(p["provision"]) or pattern.search(p["title"]))
        ]

    def in_law_text(target: str) -> List[Dict[str, Any]]:
        # 'Section 3' of the Patents Act is stored clause by clause, as 'Section 3(a)', 'Section 3(b)' ...
        return [p for anchor, p in _official_by_anchor().items() if anchor.startswith(law)
                and re.fullmatch(rf"{re.escape(target)}(\([a-z]+\))?", p["provision"], re.IGNORECASE)]

    exact = matches(name) or in_law_text(name)
    if exact or "(" not in name:
        return exact
    parent, clause = name.split("(")[0], name[name.index("("):]
    # Only accept the parent when its text really contains the sub-section asked for.
    return ([p for p in matches(parent) if name.lower() in p["content"].lower()]
            or [p for p in in_law_text(parent) if clause.split(")")[0] + ")" in p["content"]])
