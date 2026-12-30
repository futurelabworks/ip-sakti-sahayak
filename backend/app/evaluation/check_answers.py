"""Runs the answer questions one by one in the background, slowly enough for Groq's free limits."""

import threading
import time
from typing import Any, Dict, List

from app.agents import graph
from app.evaluation.answer_questions import CASES

PAUSE = 32  # seconds: one answer uses about half of the tokens allowed per minute
COMMON = [  # answers to these are saved in corpus/saved_answers.json
    ('Can I patent an ashwagandha standardized root extract with 5% withanolides?', "IN"),
    ('Can I patent classical Triphala Churna from Sharangadhara Samhita?', "IN"),
    ('Can I advertise that my churna cures diabetes?', "IN"),
    ('How do I oppose a patent on turmeric before grant?', "IN"),
    ('क्या मैं त्रिफला चूर्ण का पेटेंट ले सकता हूँ?', "IN"),
    ('What benefit sharing rate applies to an ayurvedic company with 20 crore turnover?', "IN"),
    ('I am an Indian startup. Which NBA form do I file before my herbal patent is granted?', "IN"),
    ('Our parent company is in Germany. Which biodiversity form is for us?', "IN"),
    ('What must be printed on the label of an Ayurvedic medicine?', "IN"),
    ('Can I make and sell Ayurvedic tablets at home without a licence?', "IN"),
    ('What does Section 25 of the Patents Act say?', "IN"),
    ('Can I give Ayurveda Aahara to a one year old baby?', "IN"),
    ('आयुर्वेद आहार के लेबल पर क्या लिखना ज़रूरी है?', "IN"),
    ('Does the 2024 WIPO treaty already apply?', "INT"),
    ('We buy ashwagandha from farmers who grow it. Do we still pay a share?', "IN"),
]
results: List[Dict[str, Any]] = []
_lock = threading.Lock()
_running = False


def judge(case: Dict[str, Any], state: Dict[str, Any]) -> bool:
    text = state["final_response"].lower()
    if case.get("refuse"):
        return bool(state["refusal"])
    if any(phrase.lower() in text for phrase in case.get("never", [])):
        return False
    if "any" not in case:
        return True
    return (not state["refusal"] and bool(set(case["any"]) & set(state["citations"]))
            and (not case.get("say") or any(word.lower() in text for word in case["say"])))


def _run(numbers: List[int]) -> None:
    global _running
    try:
        for n in numbers:
            case, started = CASES[n], time.monotonic()
            row: Dict[str, Any] = {"n": n, "question": case["q"]}
            try:
                state = graph.ask(case["q"], jurisdiction=case.get("jur", "IN"))
                evidence = state.get("evidence") or {}
                row.update(
                    ok=judge(case, state), seconds=round(time.monotonic() - started, 1),
                    by=evidence.get("written_by") or ("refused" if state["refusal"] else "asked for details"),
                    left_out=evidence.get("sentences_removed"), understood=(state.get("note") or {}).get("english"),
                    removed=graph.last_removed[:], citations=state["citations"], answer=state["final_response"])
            except Exception as error:  # the page must show what failed
                row.update(ok=False, by=f"crashed: {type(error).__name__}")
            results[:] = [r for r in results if r["n"] != n] + [row]
            if row.get("by") in ("model", "prepared and model", "prepared"):
                time.sleep(PAUSE)
    finally:
        _running = False


def status(only: str = "", restart: bool = False) -> Dict[str, Any]:
    """Starts a run if none is going on, and returns the results so far."""
    global _running
    with _lock:
        if not _running and (restart or not results):
            numbers = [int(n) for n in only.split(",") if n.strip().isdigit() and int(n) < len(CASES)] or list(range(len(CASES)))
            _running = True
            threading.Thread(target=_run, args=(numbers,), daemon=True).start()
    rows = sorted(results, key=lambda r: r["n"])
    return {"running": _running, "done": len(rows), "passed": sum(r["ok"] for r in rows), "total": len(CASES), "results": rows}


saved: List[Dict[str, Any]] = []


def _save() -> None:
    global _running
    try:
        for question, jurisdiction in COMMON:
            if any(s["question"] == question for s in saved):
                continue
            state = graph.ask(question, jurisdiction=jurisdiction)
            saved.append({"question": question, "jurisdiction": jurisdiction, "note": state["note"], "findings": state["findings"],
                          "written_by": state["evidence"].get("written_by"), "refusal": state["refusal"]})
            time.sleep(PAUSE)
    finally:
        _running = False


def make_saved(redo: str = "") -> Dict[str, Any]:
    """Writes the answers to the common questions in the background. redo: numbers of answers to write again."""
    global _running
    with _lock:
        if not _running and (redo or len(saved) < len(COMMON)):
            again = {COMMON[int(n)][0] for n in redo.split(",") if n.strip().isdigit() and int(n) < len(COMMON)}
            saved[:] = [s for s in saved if s["question"] not in again]
            _running = True
            threading.Thread(target=_save, daemon=True).start()
    order = [q for q, _ in COMMON]
    return {"running": _running, "total": len(COMMON), "answers": sorted(saved, key=lambda s: order.index(s["question"]))}
