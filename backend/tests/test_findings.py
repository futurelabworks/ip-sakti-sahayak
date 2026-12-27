import itertools

import pytest

from app.agents.classifier import FormulationCategory
from app.agents.graph import ask
from app.agents.scope import TOPICS
from app.agents.specialists import AGENTS
from app.rag.corpus import find_provision, get_passage, load_passages, named_provisions
from app.rag.retriever import StatutoryRetriever
from app.services.bhashini import AyurvedicEntityShield, BhashiniService

# A query containing every trigger word, so each prepared sentence is produced at least once.
EVERYTHING = (
    "foreign company startup expedited panchakarma therapy form iii benefit sharing turnover 0.1% wild sourcing sell "
    "exempt section 40 normally traded penalty violation trips nagoya consent US FDA wipo gratk treaty sanction revoke"
)


def test_every_finding_has_a_source_from_its_own_jurisdiction():
    topic_sets = [[], *[[t] for t in TOPICS], *map(list, itertools.combinations(TOPICS, 2))]
    for (name, (jurisdiction, agent)), category, topics, query in itertools.product(
        AGENTS.items(), FormulationCategory, topic_sets, (EVERYTHING, "herbal product")
    ):
        for f in agent(category.value, query, topics):
            assert f["sources"], f["text"]
            for anchor in f["sources"]:
                passage = get_passage(anchor)
                assert passage, f"{name} cites a missing passage: {anchor}"
                assert passage["jurisdiction"] == jurisdiction


def test_replaced_law_is_marked():
    status = {p["citation_anchor"]: p["status"] for p in load_passages()}
    assert status["Biological Diversity Rules 2024, Form III"] == "replaced"
    assert status["ABS Regulations 2025, 2014 Guidelines"] == "replaced"
    assert status["Drugs Rules 1945, Rule 170"] == "replaced"
    assert status["Biological Diversity Rules 2024, Form 8"] == "in_force"
    assert all(p["status"] == "not_in_force" for p in load_passages() if "GRATK" in p["citation_anchor"])


def test_no_invented_confidence_number():
    result = ask("Can I patent classical Triphala Churna?", jurisdiction="IN")
    assert "confidence_score" not in result
    cited = [c for c in result["retrieved_chunks"] if c["role"] == "cited"]
    assert result["evidence"]["cited"] == len(cited) == len(result["citations"])
    assert result["evidence"]["rechecked"] == sum(1 for c in cited if c["last_checked"])


@pytest.mark.parametrize("jurisdiction", ["IN", "INT"])
def test_jurisdictions_never_mix(jurisdiction):
    result = ask("Can I patent my classical ashwagandha churna, source it wild and export it to the US?",
                 jurisdiction=jurisdiction)
    assert result["sections"].keys() == {jurisdiction}
    assert {c["jurisdiction"] for c in result["retrieved_chunks"]} == {jurisdiction}


def test_dual_keeps_two_sections():
    result = ask("Can I patent my classical churna in India and export it to the US?")
    assert result["sections"].keys() == {"IN", "INT"}


def test_us_the_country_is_not_us_the_pronoun():
    assert ask("Tell us if we can patent a classical churna")["routing"]["active_jurisdictions"] == ["IN"]


def test_partly_covered_question_says_what_is_missing():
    result = ask("Can I patent and trademark my classical churna?", jurisdiction="IN")
    assert result["sections"]["IN"]
    assert "Trade marks" in result["final_response"]


def test_clarifying_answers_lead_to_an_answer():
    result = ask("I have a Tulsi extract for asthma", {
        "Q1_CLASSICAL_SOURCE": "No, modified ratio / modern combination",
        "Q3_INTENDED_USE": "Therapeutic medicine (cure, mitigation, or treatment of disease)",
    }, "IN")
    assert "Patents Act 1970, Section 3(e)" in result["citations"]


def test_provision_lookup():
    assert named_provisions("under section 3 (p) and Form iii") == ["Section 3(p)", "Form III"]
    assert [p["citation_anchor"] for p in find_provision("Section 6(1A)")] == ["Biological Diversity Act 2002, Section 6"]
    assert find_provision("Section 3(z)") == []


@pytest.mark.parametrize("query,jurisdiction,expected", [
    ("turnover slabs ex-factory sale price", "IN", "ABS Regulations 2025, Commercial use"),
    ("traditional knowledge aggregation of known properties", "IN", "Patents Act 1970, Section 3(p)"),
    ("statement of working three financial years", "IN", "Patents Rules 2003 (amended 2024), Rule 131"),
    ("treaty needs 15 parties", "INT", "WIPO GRATK Treaty 2024, Entry into force"),
])
def test_search_finds_the_right_passage_first(query, jurisdiction, expected):
    assert StatutoryRetriever().retrieve(query, jurisdiction)[0]["citation_anchor"] == expected


def test_legal_terms_survive_translation():
    shield = AyurvedicEntityShield()
    text = "Barred under Section 3(p) of the Act. File Form 8 for Ashwagandha. The rate is 0.2%."
    masked, names = shield.mask(text)
    assert not any(word in masked for word in ("Section 3(p)", "Form 8", "Ashwagandha", "0.2%"))
    assert shield.unmask(masked.replace("<1>", "< 1 >"), names) == text


def test_missing_translation_is_reported_not_hidden():
    service = BhashiniService()
    service.key = ""
    assert service.translate("Hello", "hi") == ("Hello", False)
