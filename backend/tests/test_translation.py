import re

from app.services import bhashini
from app.services.bhashini import BhashiniService

ANSWER = "• Register in Form 8 before the patent is granted. [Biological Diversity Rules 2024, Form 8]\n• Ask a lawyer."


def service_that_returns(monkeypatch, change, status=200):
    sent = []

    def post(url, headers, json, timeout):
        sent.append(json)
        output = [{"target": change(i["source"])} for i in json["inputData"]["input"]]
        body = {"pipelineResponse": [{"output": output}]}
        return type("Response", (), {"status_code": status, "json": lambda _self: body})()

    monkeypatch.setattr(bhashini.requests, "post", post)
    service = BhashiniService()
    service.key = "secret"
    return service, sent


def test_bullets_sources_and_form_names_survive(monkeypatch):
    service, sent = service_that_returns(monkeypatch, lambda s: f"अनुवाद {s}")
    text, translated = service.translate(ANSWER, "hi")
    first, second = text.split("\n")
    assert translated and first.startswith("• अनुवाद") and "Form 8" in first
    assert first.endswith("[Biological Diversity Rules 2024, Form 8]") and second.startswith("• अनुवाद")
    # Sources are never sent for translation.
    assert all("[" not in i["source"] for i in sent[0]["inputData"]["input"])


def test_lost_legal_term_or_error_keeps_the_english_answer(monkeypatch):
    service, _ = service_that_returns(monkeypatch, lambda s: "सिर्फ़ अनुवाद")
    assert service.translate(ANSWER, "hi") == (ANSWER, False)
    service, _ = service_that_returns(monkeypatch, lambda s: s, status=401)
    assert service.translate(ANSWER, "hi") == (ANSWER, False)


def test_translation_review_page_is_hidden_on_the_live_site(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.delenv("DEV_TOOLS", raising=False)
    assert TestClient(app).get("/api/dev/translate").status_code == 404


def test_a_lost_number_keeps_the_english_answer(monkeypatch):
    """Bhashini's Tamil once dropped both percentages of the benefit-sharing rate."""
    answer = "• The rate is 0.2% above ₹5 crore and 0.6% above ₹250 crore."
    service, _ = service_that_returns(monkeypatch, lambda s: re.sub(r"<2>|#2|www.t2.in", "%", s))
    assert service.translate(answer, "ta") == (answer, False)
    service, _ = service_that_returns(monkeypatch, lambda s: s.replace("250", ""))
    assert service.translate(answer, "ta") == (answer, False)
    service, _ = service_that_returns(monkeypatch, lambda s: s.replace("250", "२५०"))
    assert service.translate(answer, "hi")[1]


def test_a_failed_sentence_is_tried_with_another_marker(monkeypatch):
    service, sent = service_that_returns(monkeypatch, lambda s: s.replace("<1>", ""))
    text, translated = service.translate(ANSWER, "hi")
    assert translated and "Form 8" in text
    assert len(sent) == 2 and len(sent[1]["inputData"]["input"]) == 1  # only the failed sentence is sent again
