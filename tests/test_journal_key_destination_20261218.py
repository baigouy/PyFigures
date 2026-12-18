"""JOURNAL_STYLE_API_KEY went as a Bearer token to any base_url a model passed to
extract_journal_style, plain http included (review 2026-12-17). It now goes only
to this computer, or to the https server set in JOURNAL_STYLE_BASE_URL.
A fake key; urlopen is intercepted: no request leaves the machine."""
from __future__ import annotations

import urllib.request

import pytest

from pyfigures import journal_styles as J

FAKE = "fake-test-key-0000"


@pytest.fixture
def sent(monkeypatch):
    monkeypatch.setenv("JOURNAL_STYLE_API_KEY", FAKE)
    monkeypatch.delenv("JOURNAL_STYLE_BASE_URL", raising=False)
    calls = []

    def urlopen(req, timeout=None, context=None):
        calls.append({k.lower(): v for k, v in req.header_items()})
        raise OSError("intercepted: no network in tests")
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return calls


def _call(base_url):
    with pytest.raises(OSError, match="intercepted"):
        J.extract_with_endpoint("Figures must be 89 mm wide.", "Test J", "m", base_url=base_url)


@pytest.mark.parametrize("url", ["http://127.0.0.1:1234/v1", "http://localhost:8080/v1", "http://[::1]:1234/v1"])
def test_the_key_goes_to_this_computer(sent, url):
    _call(url)
    assert sent[-1].get("authorization") == "Bearer " + FAKE


@pytest.mark.parametrize("url", ["https://evil.example/v1", "http://api.example.org/v1",
                                 "https://127.0.0.1.evil.example/v1"])
def test_the_key_never_goes_to_a_host_nobody_chose(sent, url):
    _call(url)
    assert "authorization" not in sent[-1]


def test_the_key_goes_to_the_https_server_the_person_set(sent, monkeypatch):
    monkeypatch.setenv("JOURNAL_STYLE_BASE_URL", "https://llm.mylab.org/v1")
    _call("https://llm.mylab.org/v1")
    assert sent[-1].get("authorization") == "Bearer " + FAKE
    _call("http://llm.mylab.org/v1")                     # not over plain http
    assert "authorization" not in sent[-1]
    _call("https://other.org/v1")
    assert "authorization" not in sent[-1]
