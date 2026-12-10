import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app import main, scraper
from app.scraper import ScrapeError, extract_text, normalize_url

ARTICLE_HTML = """
<html><head><title>Test Article</title><script>var x = 1;</script></head>
<body>
  <nav><a href="/">Home</a> <a href="/about">About</a></nav>
  <article>
    <h1>Why tests matter</h1>
    <p>Automated tests catch regressions before users do, which keeps a team shipping with confidence.</p>
    <p>They also document how the code is expected to behave for the next person who reads it.</p>
  </article>
  <footer>Copyright 2026</footer>
</body></html>
"""

GEMINI_OK = {
    "candidates": [{"content": {"parts": [{"text": json.dumps(
        {"tldr": "Tests catch regressions early.", "key_points": ["Catch bugs", "Document behaviour"]}
    )}]}}]
}


def test_normalize_url_adds_scheme():
    assert normalize_url("example.com/page") == "https://example.com/page"


@pytest.mark.parametrize("bad", ["", "ftp://example.com", "https://user:pw@example.com"])
def test_normalize_url_rejects_bad_input(bad):
    with pytest.raises(ScrapeError):
        normalize_url(bad)


def test_extract_text_keeps_article_and_drops_noise():
    title, text = extract_text(ARTICLE_HTML)
    assert title == "Test Article"
    assert "Automated tests catch regressions" in text
    assert "var x" not in text and "Home" not in text and "Copyright" not in text


@pytest.fixture
def client(monkeypatch):
    async def public(_host):
        return None

    monkeypatch.setattr(scraper, "_ensure_public_host", public)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    return TestClient(main.app)


@respx.mock
def test_summarize_end_to_end(client):
    respx.get("https://example.com/post").mock(
        return_value=httpx.Response(200, html=ARTICLE_HTML, headers={"content-type": "text/html"})
    )
    gemini = respx.post(url__regex=r"https://generativelanguage\.googleapis\.com/.*:generateContent").mock(
        return_value=httpx.Response(200, json=GEMINI_OK)
    )

    resp = client.post("/api/summarize", json={"url": "example.com/post"})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["title"] == "Test Article"
    assert body["tldr"] == "Tests catch regressions early."
    assert body["key_points"] == ["Catch bugs", "Document behaviour"]
    assert gemini.calls.last.request.headers["x-goog-api-key"] == "test-key"


@respx.mock
def test_redirects_are_followed(client):
    respx.get("https://example.com/old").mock(
        return_value=httpx.Response(301, headers={"location": "/new"})
    )
    respx.get("https://example.com/new").mock(return_value=httpx.Response(200, html=ARTICLE_HTML))
    respx.post(url__regex=r".*generateContent").mock(return_value=httpx.Response(200, json=GEMINI_OK))

    resp = client.post("/api/summarize", json={"url": "https://example.com/old"})
    assert resp.status_code == 200
    assert resp.json()["url"] == "https://example.com/new"


@respx.mock
def test_site_error_is_reported(client):
    respx.get("https://example.com/missing").mock(return_value=httpx.Response(404))
    resp = client.post("/api/summarize", json={"url": "https://example.com/missing"})
    assert resp.status_code == 502
    assert "404" in resp.json()["detail"]


@respx.mock
def test_rate_limit_is_reported(client):
    respx.get("https://example.com/post").mock(return_value=httpx.Response(200, html=ARTICLE_HTML))
    respx.post(url__regex=r".*generateContent").mock(return_value=httpx.Response(429))
    resp = client.post("/api/summarize", json={"url": "https://example.com/post"})
    assert resp.status_code == 429


def test_private_addresses_are_refused():
    resp = TestClient(main.app).post("/api/summarize", json={"url": "http://127.0.0.1:8000/api/health"})
    assert resp.status_code == 400
    assert "private network" in resp.json()["detail"]
