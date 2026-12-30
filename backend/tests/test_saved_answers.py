"""Saved answers must stay true to the law files."""

import pytest

from app.agents import saved_answers
from app.agents.graph import ask, retriever


@pytest.mark.parametrize("saved", saved_answers.load().values(), ids=lambda s: s["question"][:50])
def test_saved_answer_is_shown_and_its_proof_is_still_in_the_law(saved):
    result = ask(saved["question"], jurisdiction=saved["jurisdiction"])
    assert not result["refusal"] and "Saved answer" in result["evidence"]["label"]
    for findings in saved["findings"].values():
        assert findings
        for f in findings:
            assert f["sources"] and f["text"] in result["final_response"]
            for q in f["quotes"]:
                assert any(q["quote"] in p["content"] for p in retriever.by_id.values() if p["citation_anchor"] == q["anchor"])


def test_other_questions_are_not_matched():
    assert saved_answers.find("A question that nobody saved?", "IN") is None
    assert saved_answers.key("Can I patent  it?", "in") == saved_answers.key("can i patent it", "IN")
