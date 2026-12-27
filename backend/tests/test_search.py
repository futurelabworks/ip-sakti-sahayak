import json

import pytest
from fastapi.testclient import TestClient

from app.evaluation import compare_search
from app.evaluation.search_questions import QUESTIONS
from app.main import app
from app.rag import vector_store
from app.rag.corpus import get_official, get_passage, load_official, load_passages, with_official_text
from app.rag.search import HybridSearch, merge_ranks
from app.services import embeddings

KEYS = ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "SUPABASE_URL", "SUPABASE_SECRET_KEY",
        "GROQ_API_KEY", "NVIDIA_API_KEY", "DEV_TOOLS",
        "BHASHINI_USER_ID", "BHASHINI_ULCA_API_KEY")


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)


class FakeDatabase:
    """Behaves like the two Supabase endpoints that the code uses."""

    def __init__(self):
        self.rows = {}

    def call(self, method, path, **kwargs):
        body = []
        if method == "GET":
            body = [{"id": r["id"], "content_hash": r["content_hash"]} for r in self.rows.values()]
        elif method == "DELETE":
            del self.rows[kwargs["params"]["id"].removeprefix("eq.")]
        elif path.startswith("rpc/"):
            ids = [i for i, r in self.rows.items() if r["jurisdiction"] == kwargs["json"]["p_jurisdiction"]]
            body = [{"id": i, "similarity": 0.9} for i in reversed(ids)]
        else:
            self.rows.update({r["id"]: r for r in kwargs["json"]})
        return type("Response", (), {"json": lambda _self: body})()


@pytest.fixture
def database(monkeypatch):
    fake = FakeDatabase()
    embedded = []
    monkeypatch.setattr(vector_store, "_call", fake.call)
    monkeypatch.setattr(embeddings, "embed", lambda texts, *a, **k: embedded.extend(texts) or [[0.1] * 1024 for _ in texts])
    fake.embedded = embedded
    return fake


def test_sync_embeds_only_what_changed(database):
    total = len(load_passages()) + len(load_official())
    assert vector_store.sync() == {"total": total, "updated": total, "removed": 0}
    assert vector_store.sync() == {"total": total, "updated": 0, "removed": 0}
    first = next(iter(database.rows))
    database.rows[first]["content_hash"] = "old"
    database.rows["deleted_law"] = {"id": "deleted_law", "content_hash": "x", "jurisdiction": "IN"}
    assert vector_store.sync() == {"total": total, "updated": 1, "removed": 1}
    assert len(database.embedded) == total + 1


def test_hybrid_uses_both_and_keeps_jurisdictions_apart(database):
    search = HybridSearch()
    search.sync()
    assert search.status == "keyword and vector"
    hits = search.retrieve("benefit sharing turnover", "IN", top_k=8)
    assert hits and {h["jurisdiction"] for h in hits} == {"IN"}
    # A Hindi question has no keyword match, so any result proves that vector search is used.
    assert search.keyword.retrieve("क्या पेटेंट", "IN") == []
    assert search.retrieve("क्या पेटेंट", "IN")


def test_failure_falls_back_to_keywords_and_does_not_retry_every_time(database, monkeypatch):
    search = HybridSearch()
    search.sync()
    calls = []

    def broken(*args, **kwargs):
        calls.append(1)
        raise embeddings.EmbeddingError("down")

    monkeypatch.setattr(embeddings, "embed", broken)
    for _ in range(3):
        assert search.retrieve("statement of working", "IN")[0]["citation_anchor"].endswith("Rule 131")
    assert len(calls) == 1


def test_without_keys_the_app_still_searches():
    search = HybridSearch()
    search.start()
    assert search.status == "keyword only" and search.retrieve("statement of working", "IN")


def test_merge_ranks_rewards_agreement():
    assert merge_ranks(["a", "b", "c"], ["b", "d"])[0] == "b"


def test_errors_never_contain_the_key(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "super-secret")

    def fail(*args, **kwargs):
        raise embeddings.requests.ConnectionError("Bearer super-secret")

    monkeypatch.setattr(embeddings.requests, "post", fail)
    with pytest.raises(embeddings.EmbeddingError) as error:
        embeddings.embed(["x"])
    assert "super-secret" not in str(error.value)


def test_dev_pages_are_hidden_on_the_live_site(monkeypatch):
    client = TestClient(app)
    assert client.get("/api/dev/setup-check").status_code == 404
    assert client.get("/api/dev/compare-search").status_code == 404
    monkeypatch.setenv("DEV_TOOLS", "1")
    assert client.get("/api/dev/setup-check").json() == {
        "bhashini": "not set: BHASHINI_USER_ID, BHASHINI_ULCA_API_KEY", "cloudflare": "not set", "groq": "not set", "nvidia": "not set", "supabase": "not set"}


def test_search_questions_point_to_real_rules():
    for jurisdiction, english, hindi, expected in QUESTIONS:
        assert english and hindi
        assert get_passage(expected)["jurisdiction"] == jurisdiction, expected


def test_comparison_report_runs(monkeypatch, database):
    monkeypatch.setattr(compare_search, "embed", lambda texts: [[0.1] * 1024 for _ in texts])
    compare_search.compare.cache_clear()
    report = compare_search.compare()
    compare_search.compare.cache_clear()
    assert set(report["scores"]) == {"english", "hindi"}
    json.dumps(report)


def test_law_text_and_its_summary_count_as_one_rule():
    search = HybridSearch()
    found = search.retrieve("aggregation or duplication of known properties of traditionally known component", "IN", top_k=5)
    anchors = [p["citation_anchor"] for p in found]
    assert anchors[0] == "Patents Act 1970, Section 3(p)" and found[0]["kind"] == "summary"
    assert len(anchors) == len(set(anchors))


def test_search_finds_law_text_that_has_no_summary():
    found = HybridSearch().retrieve("opposition to the patent representation Form 7(A)", "IN", top_k=3)
    assert "Patents Rules 2003, Rule 55" in [p["citation_anchor"] for p in found if p["kind"] == "official"]
