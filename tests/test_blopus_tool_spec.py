"""Unit tests. Nothing here touches the network."""

from types import SimpleNamespace

import pytest

from llama_index.core.tools.tool_spec.base import BaseToolSpec
from llama_index.tools.blopus import BlopusToolSpec


def _hit(**kw):
    base = dict(
        title="T", url="https://example.com/a", snippet="S", domain="example.com",
        score=0.9, published_at=1700000000, language="en", content=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _search_response(**kw):
    base = dict(
        query="q", results=[_hit()], count=1, offset=0,
        quota_clamped=False, requested_count=None, freshness_relaxed=False, note=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


class _StubClient:
    def __init__(self, response=None):
        self.response = response or _search_response()
        self.calls = []

    def search(self, query, **kw):
        self.calls.append((query, kw))
        return self.response

    def fetch(self, urls, **kw):
        self.calls.append((urls, kw))
        return self.response


@pytest.fixture
def spec(monkeypatch):
    s = BlopusToolSpec(api_key="blp_live_test")
    s._client = _StubClient()
    return s


def test_it_is_a_real_tool_spec(spec):
    assert isinstance(spec, BaseToolSpec)
    assert spec.spec_functions == ["blopus_search", "blopus_fetch"]


def test_to_tool_list_produces_two_usable_tools(spec):
    tools = spec.to_tool_list()
    names = {t.metadata.name for t in tools}
    assert names == {"blopus_search", "blopus_fetch"}
    # The docstring becomes the description an LLM reads, so it must not be empty.
    for t in tools:
        assert t.metadata.description and len(t.metadata.description) > 40


def test_the_one_topic_rule_reaches_the_model(spec):
    search = next(t for t in spec.to_tool_list() if t.metadata.name == "blopus_search")
    assert "ONE TOPIC PER SEARCH" in search.metadata.description


def test_missing_api_key_says_what_to_do(monkeypatch):
    monkeypatch.delenv("BLOPUS_API_KEY", raising=False)
    with pytest.raises(ValueError) as e:
        BlopusToolSpec()
    assert "BLOPUS_API_KEY" in str(e.value)


def test_api_key_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("BLOPUS_API_KEY", "blp_live_fromenv")
    BlopusToolSpec()  # must not raise


def test_search_returns_flattened_results(spec):
    out = spec.blopus_search("postgres replication")
    assert out["results"][0]["url"] == "https://example.com/a"


def test_constructor_defaults_apply(monkeypatch):
    s = BlopusToolSpec(api_key="k", count=30, freshness="pw", news_only=True)
    s._client = _StubClient()
    s.blopus_search("x")
    _, kw = s._client.calls[0]
    assert kw["count"] == 30 and kw["freshness"] == "pw" and kw["news_only"] is True


def test_per_call_arguments_override_the_defaults(monkeypatch):
    s = BlopusToolSpec(api_key="k", count=30)
    s._client = _StubClient()
    s.blopus_search("x", count=10)
    _, kw = s._client.calls[0]
    assert kw["count"] == 10


def test_unset_optional_filters_are_not_sent(spec):
    # The API forbids unknown or null extras, so sending language=None would 422.
    spec.blopus_search("x")
    _, kw = spec._client.calls[0]
    assert "language" not in kw and "include_domains" not in kw


def test_quota_clamping_is_surfaced(monkeypatch):
    s = BlopusToolSpec(api_key="k")
    s._client = _StubClient(_search_response(quota_clamped=True, requested_count=50))
    out = s.blopus_search("x", count=50)
    assert out["quota_clamped"] is True and out["requested_count"] == 50


def test_multi_topic_note_is_passed_through(monkeypatch):
    s = BlopusToolSpec(api_key="k")
    s._client = _StubClient(_search_response(note="you merged several topics"))
    assert "merged" in s.blopus_search("a, b, c")["note"]


def test_fetch_normalises_a_single_result(monkeypatch):
    s = BlopusToolSpec(api_key="k")
    s._client = _StubClient(SimpleNamespace(
        url="https://a/b", title="T", content="body", domain="a",
        published_at=1, language="en", found=True))
    out = s.blopus_fetch(["https://a/b"])
    assert out["results"][0]["content"] == "body"
    assert out["failed_urls"] == []


def test_fetch_reports_missing_urls(monkeypatch):
    s = BlopusToolSpec(api_key="k")
    s._client = _StubClient(SimpleNamespace(
        results=[SimpleNamespace(url="https://a/b", title="T", content="body", domain="a",
                                 published_at=1, language="en", found=True)],
        failed_results=[SimpleNamespace(url="https://missing/x", found=False)],
        count=1))
    assert s.blopus_fetch(["https://a/b", "https://missing/x"])["failed_urls"] == [
        "https://missing/x"
    ]


def test_fetch_accepts_a_bare_string(monkeypatch):
    s = BlopusToolSpec(api_key="k")
    s._client = _StubClient(SimpleNamespace(
        url="https://a/b", title="T", content="body", domain="a",
        published_at=1, language="en", found=True))
    # An LLM will pass a single string sooner or later; that must not blow up.
    assert s.blopus_fetch("https://a/b")["results"][0]["url"] == "https://a/b"


# ------------------------------------------------------------------- min_words
def test_min_words_is_forwarded(spec):
    spec.blopus_search("x", min_words=120)
    _, kw = spec._client.calls[0]
    assert kw["min_words"] == 120


def test_min_words_constructor_default_applies(monkeypatch):
    s = BlopusToolSpec(api_key="k", min_words=250)
    s._client = _StubClient()
    s.blopus_search("x")
    _, kw = s._client.calls[0]
    assert kw["min_words"] == 250


def test_min_words_absent_when_unset(spec):
    spec.blopus_search("x")
    _, kw = spec._client.calls[0]
    assert "min_words" not in kw


def test_min_words_reaches_the_model_description(spec):
    search = next(t for t in spec.to_tool_list() if t.metadata.name == "blopus_search")
    assert "min_words" in search.metadata.description


# --------------------------------------------------------------- include_images
def test_include_images_is_forwarded(spec):
    spec.blopus_search("x", include_images=True)
    _, kw = spec._client.calls[0]
    assert kw["include_images"] is True


def test_include_images_absent_when_not_asked(spec):
    """Never send the flag unset: it costs tokens and an older gateway 422s on extras."""
    spec.blopus_search("x")
    _, kw = spec._client.calls[0]
    assert "include_images" not in kw


def test_include_images_constructor_default_applies(monkeypatch):
    s = BlopusToolSpec(api_key="k", include_images=True)
    s._client = _StubClient()
    s.blopus_search("x")
    _, kw = s._client.calls[0]
    assert kw["include_images"] is True


def test_word_count_is_surfaced(spec):
    """word_count rides along on every hit, filtered or not."""
    spec._client.response = _search_response(results=[_hit(word_count=512)])
    out = spec.blopus_search("x")
    assert out["results"][0]["word_count"] == 512


# ---------------------------------------------------------------------- topics
def test_topics_are_forwarded(spec):
    spec.blopus_search("x", topics=["cybersecurity"], exclude_topics=["sports"])
    _, kw = spec._client.calls[0]
    assert kw["topics"] == ["cybersecurity"]
    assert kw["exclude_topics"] == ["sports"]


def test_topics_absent_when_not_asked(spec):
    """An unset filter must not be sent: the API forbids unknown/None extras."""
    spec.blopus_search("x")
    _, kw = spec._client.calls[0]
    assert "topics" not in kw and "exclude_topics" not in kw


def test_topics_constructor_default_applies(monkeypatch):
    s = BlopusToolSpec(api_key="k", topics=["ai"])
    s._client = _StubClient()
    s.blopus_search("x")
    _, kw = s._client.calls[0]
    assert kw["topics"] == ["ai"]
