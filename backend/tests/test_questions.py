"""Every question must cite the right passage, be refused for the right reason, or ask for details."""

import json
from pathlib import Path

import pytest

from app.agents.graph import ask

CASES = json.loads((Path(__file__).parent / "questions.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[f"{c['q'][:60]}-{c.get('jur', 'IN')}" for c in CASES])
def test_question(case):
    result = ask(case["q"], jurisdiction=case.get("jur", "IN"))
    refusal = result.get("refusal")

    if "refuse" in case:
        assert refusal and refusal["kind"] == case["refuse"]
        assert not result["citations"] and not result["sections"]
    elif case.get("clarify"):
        assert result["needs_clarification"] and result["clarifying_questions"]
    else:
        assert not refusal, refusal
        assert not result["needs_clarification"]
        for anchor in case["cite"]:
            assert anchor in result["citations"]
        for phrase in case.get("must", []):
            assert phrase in result["final_response"]
        for phrase in case.get("must_not", []):
            assert phrase not in result["final_response"]
