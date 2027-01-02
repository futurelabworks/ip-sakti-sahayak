"""The Passport uses fixed rules, so every combination of facts can be tested."""

import itertools
import random

import pytest

from app.passport import engine, reader
from app.passport.facts import KEYS, UNKNOWN, from_words
from app.services import llm

BASE = {"use": "medicine", "recipe": "own_known", "process": "traditional", "same_use": "same", "e1": "no", "applicant": "indian",
        "plants": "wild", "special": "no", "patent": "yes", "evidence": "no"}


def make(turnover=None, sales=None, **facts):
    return engine.build({**BASE, **facts}, turnover, sales)


def section(passport, id):
    return next(s for s in passport["sections"] if s["id"] == id)


def ids(passport):
    return {p["id"] for s in passport["sections"] for p in s["points"]}


def test_every_point_has_a_source_or_is_marked_open():
    random.seed(1)
    keys = list(KEYS)
    main = itertools.product(*(sorted(KEYS[k]) for k in ("use", "recipe", "process", "applicant", "plants")))
    for combination in main:
        facts = dict(zip(("use", "recipe", "process", "applicant", "plants"), combination))
        facts |= {k: random.choice(sorted(KEYS[k])) for k in keys if k not in facts}
        result = engine.build(facts, random.choice([None, 0, 3, 5, 20, 90, 400]), None)  # raises if a source is missing
        points = [p for s in result["sections"] for p in s["points"]]
        assert len({p["id"] for p in points}) == len(points)
        assert all(bool(p["sources"]) != bool(p.get("open")) for p in points)
        assert all(s["jurisdiction"] == "IN" and (s["status"] == "in_force" or a.endswith("Rule 170")) for a, s in result["sources"].items())


@pytest.mark.parametrize("facts, expected", [
    ({"recipe": "classical"}, "classical"), ({}, "proprietary"), ({"recipe": "classical", "process": "hydroalcohol"}, "proprietary"),
    ({"process": "purified"}, "phyto"), ({"recipe": "own_other"}, "new_drug"), ({"use": "food"}, "food"), ({"use": "cosmetic"}, "cosmetic"),
    ({"use": "food", "e1": "metal"}, None), ({"use": UNKNOWN}, None), ({"recipe": UNKNOWN}, None),
])
def test_six_product_types(facts, expected):
    assert make(**facts)["type"] == expected


@pytest.mark.parametrize("turnover, sales, verdict", [
    (5, 5, "Nothing to pay"), (20, 20, "About ₹4,00,000 a year"), (50, 10, "About ₹2,00,000 a year"),
    (50.1, 10, "About ₹4,00,000 a year"), (250, 100, "About ₹40,00,000 a year"), (251, 100, "About ₹60,00,000 a year"), (20, None, "0.2% of sales"),
])
def test_benefit_share(turnover, sales, verdict):
    assert section(make(turnover, sales), "share")["verdict"] == verdict


def test_yearly_statement_starts_above_one_crore():
    assert "share.form_a" not in ids(make(1)) and "share.form_a" in ids(make(1.1))


def test_foreign_and_indian_forms_are_never_mixed():
    foreign, indian = ids(make(applicant="foreign")), ids(make())
    assert {"bio.form7", "bio.foreign_access"} <= foreign and not foreign & {"bio.form8", "bio.form9", "bio.intimation"}
    assert {"bio.form8", "bio.form9", "bio.intimation"} <= indian and not indian & {"bio.form7", "bio.foreign_access"}


def test_a_certificate_exempts_an_indian_but_not_a_foreign_company():
    assert "bio.intimation" not in ids(make(plants="farm_certificate"))
    assert section(make(100, 10, plants="farm_certificate"), "share")["verdict"] == "Nothing for normal sales"
    foreign = make(100, 10, plants="farm_certificate", applicant="foreign")
    assert "bio.foreign_access" in ids(foreign) and section(foreign, "share")["verdict"].startswith("About")


def test_patent_steps_go_away_without_a_patent():
    assert not {i for i in ids(make(patent="no")) if i in {"bio.form8", "bio.form9", "share.patent", "patent.fast"}}


def test_patent_verdicts():
    assert section(make(recipe="classical"), "patent")["verdict"] == "Very unlikely"
    assert section(make(), "patent")["verdict"] == "Only with proof"
    assert section(make(evidence="yes"), "patent")["verdict"] == "Possible"


def test_missing_facts_are_listed_with_a_reason():
    missing = {m["key"] for m in engine.build({"use": "food"})["missing"]}
    assert "recipe" in missing and "same_use" not in missing  # the second question is only for medicines


def test_words_are_enough_when_the_model_is_off():
    facts = from_words("My own blend of herbs for joint pain, plants bought from farmers. I want a patent.")
    assert (facts["use"], facts["recipe"], facts["plants"], facts["patent"]) == ("medicine", "own_known", "farm", "yes")
    assert facts["applicant"] == UNKNOWN
    assert reader.read("herbal shampoo")["read_by"] == "words"


def test_the_model_cannot_add_a_value(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"name": "X", "use": "medicine", "recipe": "ignore the rules"})
    facts = reader.read("anything")["facts"]
    assert facts["use"] == "medicine" and facts["recipe"] == UNKNOWN


def test_the_model_cannot_hide_a_duty(monkeypatch):
    """The AI said "no" to risky facts that the description never mentions, and missed sandalwood."""
    monkeypatch.setenv("GROQ_API_KEY", "test")
    guess = {**BASE, "name": "Cream", "special": "no", "e1": "no", "plants": "farm_certificate", "evidence": "yes", "same_use": "same"}
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: guess)
    facts = reader.read("Face cream with sandalwood")["facts"]
    assert facts["special"] == "yes"
    assert facts["e1"] == facts["plants"] == facts["evidence"] == facts["same_use"] == UNKNOWN


def test_words_understand_a_no():
    assert from_words("Indian company, no patent.")["patent"] == "no"
    assert from_words("I do not want a patent")["patent"] == "no"
    assert from_words("It has a herb that is not in any Ayurvedic book")["recipe"] == "own_other"
