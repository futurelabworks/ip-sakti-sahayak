"""The writer may only show a sentence that is proved by the exact words of a source."""

import pytest

from app.agents import graph, understand, writer
from app.rag.corpus import get_official
from app.services import llm

PENALTY = get_official("Drugs and Magic Remedies Act 1954, Section 7")
QUOTE = "in the case of the first conviction, with imprisonment which may extend to six months, or with fine, or with both"
GOOD = {"text": "A first conviction can bring up to six months in prison, a fine, or both.", "proof": [{"source": 1, "quote": QUOTE}]}


@pytest.fixture
def models(monkeypatch):
    """Fake models: set .points and .verdicts."""
    class Fake:
        points, verdicts, calls, corrected, second = [GOOD], {}, [], None, "supported"

        def __call__(self, model, system, user, schema, **_):
            self.calls.append((model, user))
            if model == llm.WRITE_MODEL:
                return {"points": self.points, "not_answered": None}
            if model == llm.UNDERSTAND_MODEL and "verdicts" not in schema["properties"]:
                return self.note
            return {"verdicts": [{"statement": n, "verdict": self.verdicts.get(n, "supported") if model == llm.CHECK_MODEL else self.second,
                                  "reason": "", "corrected": self.corrected} for n in range(1, 7)]}

    fake = Fake()
    fake.calls = []
    monkeypatch.setattr(llm, "ask_json", fake)
    monkeypatch.setenv("GROQ_API_KEY", "test")
    return fake


def texts(result):
    return [f["text"] for f in result["findings"]]


def test_a_proved_sentence_is_kept_with_the_exact_words(models):
    result = writer.write("Can I go to jail?", [PENALTY], [])
    assert texts(result) == [GOOD["text"]]
    assert result["findings"][0]["quotes"][0]["quote"] in PENALTY["content"]


@pytest.mark.parametrize("change", [
    {"proof": [{"source": 1, "quote": "imprisonment which may extend to ten years, or with fine"}]},  # invented quote
    {"proof": [{"source": 9, "quote": QUOTE}]},  # source that does not exist
    {"proof": []},
    {"text": "A first conviction brings 12 months in prison."},  # number that is not in the law
    {"text": "Section 99 brings up to six months in prison."},  # section that is not in the law
])
def test_an_unproved_sentence_is_removed(models, change):
    models.points = [GOOD, {**GOOD, **change}]
    result = writer.write("Can I go to jail?", [PENALTY], [])
    assert texts(result) == [GOOD["text"]] and len(result["removed"]) == 1


def test_the_second_model_can_remove_a_sentence(models):
    models.points = [GOOD, {**GOOD, "text": "You will always go to prison."}]
    models.verdicts = {2: "not_supported"}
    assert texts(writer.write("Can I go to jail?", [PENALTY], [])) == [GOOD["text"]]


def test_no_check_means_no_ai_answer(monkeypatch, models):
    """If the checking model is down, unchecked sentences must never be shown."""
    def checker_down(model, *args, **kwargs):
        if model == llm.CHECK_MODEL:
            raise llm.LLMError("limit")
        return models(model, *args, **kwargs)

    models.note = {"language": "en", "english": "x", "intent": "law", "topics": ["advertising"],
                   "depends_on_product_type": False, "searches": []}
    monkeypatch.setattr(llm, "ask_json", checker_down)
    result = graph.ask("Can I advertise that my churna cures diabetes?")
    assert result["evidence"]["written_by"] == "prepared" and result["citations"]


def test_hindi_question_is_understood_and_answered(models):
    models.note = {"language": "hi", "english": "Can I patent Triphala Churna?", "intent": "law", "topics": ["patent"],
                   "depends_on_product_type": False, "searches": ["traditional knowledge not an invention"]}
    models.points = []
    result = graph.ask("क्या मैं त्रिफला चूर्ण का पेटेंट ले सकता हूँ?")
    assert "Patents Act 1970, Section 3(p)" in result["citations"] and result["note"]["language"] == "hi"


def test_word_rules_still_stop_a_medical_question(models):
    models.note = {"language": "en", "english": "Which herb is best for diabetes?", "intent": "law", "topics": ["patent"],
                   "depends_on_product_type": False, "searches": []}
    assert graph.ask("Which herb is best for diabetes?")["refusal"]["kind"] == "medical"


def test_source_text_stays_inside_the_free_limit():
    many = [{**PENALTY, "chunk_id": str(n), "content": "word " * 1000} for n in range(30)]
    assert sum(len(s["content"]) for s in writer.pick_sources(many)) <= writer.TOTAL_CHARS


def test_error_never_contains_the_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "super-secret")
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: type("R", (), {
        "status_code": 401, "headers": {}, "json": lambda s: {"error": {"code": "invalid_api_key"}}})())
    with pytest.raises(llm.LLMError) as error:
        llm.ask_json(llm.WRITE_MODEL, "s", "u", understand.SCHEMA)
    assert "super-secret" not in str(error.value)


def test_a_rejected_point_can_be_reworded_but_only_if_a_third_check_agrees(models):
    models.points = [{**GOOD, "text": "You will go to prison for six months."}]
    models.verdicts, models.corrected = {1: "not_supported"}, "A first conviction can bring up to six months in prison."
    result = writer.write("Can I go to jail?", [PENALTY], [])
    assert texts(result) == [models.corrected] and result["answers_directly"] and not result["removed"]
    models.second = "not_supported"
    assert not texts(writer.write("Can I go to jail?", [PENALTY], []))
    models.second, models.corrected = "supported", "A first conviction brings 12 months."  # wrong number
    assert not texts(writer.write("Can I go to jail?", [PENALTY], []))


def test_prepared_answer_stays_when_the_main_point_fails(models):
    models.note = {"language": "en", "english": "x", "intent": "law", "topics": ["advertising"],
                   "depends_on_product_type": False, "searches": []}
    models.points = [GOOD]
    models.verdicts = {1: "not_supported"}
    result = graph.ask("Can I advertise that my churna cures diabetes?")
    assert "Do not advertise" in result["final_response"]


def test_a_joined_quote_is_reduced_to_words_that_really_stand_in_the_law():
    joined = QUOTE + " and the court may close the company"
    found = writer.find_quote(joined, PENALTY["content"])
    assert found in PENALTY["content"] and "company" not in found
    assert writer.find_quote("a fine and prison for the owner of the company", PENALTY["content"]) is None


def test_a_point_that_talks_about_the_source_text_is_not_shown(models):
    models.verdicts, models.corrected = {1: "not_supported"}, "The source text does not say how long the term is."
    assert not texts(writer.write("Can I go to jail?", [PENALTY], []))


def test_a_number_written_in_words_counts_as_the_same_number():
    law = [{"citation_anchor": "X", "title": "", "content": "infants up to the age of twenty-four months, a fee of fifty rupees"}]
    assert writer.numbers_and_references_match("Not for infants up to 24 months. The fee is 50 rupees.", law, "")
    assert not writer.numbers_and_references_match("Not for infants up to 36 months.", law, "")


def test_a_source_is_sent_to_the_checker_only_once(models):
    models.points = [GOOD, GOOD, GOOD]
    writer.write("Can I go to jail?", [PENALTY], [])
    checked = next(user for model, user in models.calls if model == llm.CHECK_MODEL)
    assert checked.count(PENALTY["content"]) == 1 and "Statement 3 (sources S1)" in checked


@pytest.mark.parametrize("question, source, words", [
    ("I found an unknown medicinal plant in the forest. Can I patent the plant itself?", "Patents Act 1970, Section 3(j)", "No."),
    ("Can I send my research results on neem to a university in Japan?", "Biological Diversity Act 2002, Section 20", "approval"),
    ("Can I give Ayurveda Aahara to a one year old baby?", "FSSAI Ayurveda Aahara 2022, Critical Formulation Constraints", "24 months"),
])
def test_prepared_answer_hits_the_point_without_the_model(models, question, source, words):
    models.note = {"language": "en", "english": question, "intent": "law", "topics": ["biodiversity" if "neem" in question else "licensing"],
                   "depends_on_product_type": False, "searches": []}
    models.points = []
    result = graph.ask(question)
    assert source in result["citations"] and words in result["final_response"]


def test_wording_that_misleads_or_translates_badly_is_changed():
    assert writer._tidy("You may not advertise this.", "Can I?", 0) == "You must not advertise this."
    assert writer._tidy("It may not be patentable.", "Can I?", 0) == "It may not be patentable."
    assert writer._tidy("Yes, the rate is 0.2 %.", "What rate applies?", 0) == "The rate is 0.2%."
    assert writer._tidy("Yes, you can.", "Can I?", 0) == "Yes, you can."


def test_comments_about_the_check_are_removed():
    text = "The applicant may reply within two months. The rules provided do not specify a separate period for you."
    assert writer._without_comments(text) == "The applicant may reply within two months."
    assert writer._without_comments("He must tell the applicant (not you) within one month.") == "He must tell the applicant within one month."
    assert writer._without_comments("It is decided within one month from the end of the case, not specifically after the hearing.") == "It is decided within one month from the end of the case."


def test_long_sections_are_answered_from_a_full_summary():
    result = graph.ask("What does Section 25 of the Patents Act say?")
    assert "within one year" in result["final_response"] and "before the patent is granted" in result["final_response"]


def test_a_busy_model_is_not_reported_as_missing_law(monkeypatch, models):
    def busy(model, *args, **kwargs):
        if model == llm.WRITE_MODEL:
            raise llm.LLMError("limit")
        return models(model, *args, **kwargs)

    models.note = {"language": "en", "english": "x", "intent": "law", "topics": ["patent"], "depends_on_product_type": False, "searches": []}
    monkeypatch.setattr(llm, "ask_json", busy)
    assert graph.ask("Who can own a herbal patent together?")["refusal"]["kind"] == "busy"
    assert "eighteen months" in graph.ask("I forgot to pay the renewal fee and lost my herbal patent. Can I get it back?")["final_response"]


def test_cancelling_a_patent_has_a_prepared_answer(models):
    models.note = {"language": "en", "english": "x", "intent": "law", "topics": ["patent"], "depends_on_product_type": False, "searches": []}
    models.points = []
    assert "Patents Act 1970, Section 64" in graph.ask("Can someone cancel my herbal patent after it is granted?")["citations"]
