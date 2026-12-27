"""The official law text must be complete, and every summary must point to text that exists."""

import re

import pytest

from app.agents.graph import ask
from app.rag.corpus import get_official, load_official, load_passages

LAWS = {  # law: last section
    "Patents Act 1970": "Section 162", "Patents Rules 2003": "Rule 139", "Biological Diversity Act 2002": "Section 65",
    "Biological Diversity Rules 2024": "Rule 26", "ABS Regulations 2025": "Regulation 14",
    "Drugs and Magic Remedies Act 1954": "Schedule", "Drugs & Cosmetics Act 1940": "Section 33P",
    "Drugs Rules 1945": "Rule 169", "FSSAI Ayurveda Aahara 2022": "Regulation 14",
    "WIPO GRATK Treaty 2024": "Article 22", "Nagoya Protocol": "Article 36",
}
KEY_TEXT = [
    ("Patents Act 1970, Section 3(p)", "in effect, is traditional knowledge"),
    ("Patents Act 1970, Section 3(d)", "enhancement of the known efficacy"),
    ("Patents Act 1970, Section 25", "indigenous community"),
    ("Patents Rules 2003, Rule 131", "every period of three financial years"),
    ("Biological Diversity Act 2002, Section 6", "(1A)"),
    ("Biological Diversity Act 2002, Section 55", "fifty lakh rupees"),
    ("Biological Diversity Rules 2024, Rule 16", "Form 8"),
    ("Biological Diversity Rules 2024, Rule 19", "Form 11A"),
    ("ABS Regulations 2025, Regulation 5", "\nAbove 50 crore to 250 crore | 0.4%"),
    ("Drugs and Magic Remedies Act 1954, Schedule", "9. Diabetes"),
    ("Drugs Rules 1945, Rule 158B", "Pilot study"),
    ("FSSAI Ayurveda Aahara 2022, Regulation 3", "No person shall add vitamins"),
    ("WIPO GRATK Treaty 2024, Article 17", "15 eligible parties"),
]


def test_every_law_is_loaded_to_its_last_section():
    assert {p["act_name"] for p in load_official()} == set(LAWS)
    for act, last in LAWS.items():
        assert get_official(f"{act}, {last}"), f"{act} stops before {last}"


@pytest.mark.parametrize("anchor,text", KEY_TEXT)
def test_key_sections_contain_the_expected_words(anchor, text):
    assert text in get_official(anchor)["content"]


def test_every_part_has_a_source_date_and_clean_text():
    passages = load_official()
    assert len({p["chunk_id"] for p in passages}) == len(passages)
    for p in passages:
        assert p["source_url"].startswith("https://") and re.fullmatch(r"\d{4}-\d\d-\d\d", p["as_on"]), p["chunk_id"]
        assert 40 <= len(p["content"]) <= 3000, p["chunk_id"]
        assert "GAZETTE OF INDIA" not in p["content"], p["chunk_id"]


def test_summaries_link_only_to_text_that_exists():
    linked = [p for p in load_passages() if p["official"]]
    assert len(linked) >= 27
    for p in linked:
        for anchor in p["official"]:
            law = get_official(anchor)
            assert law, f"{p['citation_anchor']} links to missing text: {anchor}"
            assert law["jurisdiction"] == p["jurisdiction"]


def test_answers_carry_the_law_text_for_the_source_panel():
    result = ask("Can I patent classical Triphala Churna?")
    cited = next(c for c in result["retrieved_chunks"] if c["citation_anchor"] == "Patents Act 1970, Section 3(p)")
    assert "traditional knowledge" in cited["official"][0]["content"] and cited["official"][0]["as_on"] == "2026-05-05"


def test_summaries_are_plain_text_and_tables_have_equal_columns():
    for p in load_passages():
        assert "*" not in p["content"], p["citation_anchor"]
    for p in load_official():
        block = []
        for line in [*p["content"].split("\n"), ""]:
            if " | " in line:
                block.append(line.count(" | "))
            else:
                assert len(set(block)) <= 1 and len(block) != 1, p["chunk_id"]
                block = []
