import json

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def stream(query, **extra):
    response = client.post("/api/analyze/stream", json={"query": query, **extra})
    return [json.loads(line[6:]) for line in response.text.split("\n\n") if line.startswith("data: ")]


def test_health():
    body = client.get("/api/health").json()
    assert body["status"] == "healthy" and body["passages"] > 30


def test_stream_answer_refusal_and_questions():
    done = stream("Can I advertise that my churna cures diabetes?", forced_jurisdiction="IN")[-1]
    assert done["event"] == "complete" and done["result"]["status"] == "completed"
    refused = stream("What is the capital of France?")[-1]
    assert refused["result"]["status"] == "refused" and refused["result"]["refusal"]["kind"] == "out_of_scope"
    assert stream("I have a Tulsi extract for asthma")[-1]["event"] == "clarification"


def test_same_answer_with_and_without_streaming():
    payload = {"query": "Can I patent classical Triphala Churna?", "forced_jurisdiction": "IN"}
    assert client.post("/api/analyze", json=payload).json() == stream(**payload)[-1]["result"]


def test_expert_summary_does_not_pretend_to_be_sent():
    body = client.post("/api/escalate", json={
        "user_query": "q", "product_category": "x", "applicant_name": "n", "contact_email": "a@b.in"}).json()
    assert body["status"] == "DRAFT" and "not been sent" in body["message"]


def test_empty_question_is_rejected():
    assert client.post("/api/analyze", json={"query": ""}).status_code == 422


def test_only_the_needed_specialists_are_streamed():
    nodes = [e["node"] for e in stream("Can I advertise that my churna cures diabetes?", forced_jurisdiction="IN")
             if e["event"] == "node_complete"]
    assert nodes == ["scope", "classify", "route", "regulatory_agent", "synthesis"]
