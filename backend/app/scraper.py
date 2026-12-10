"""Fetch a public web page and pull out its readable text."""

import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

USER_AGENT = "Mozilla/5.0 (compatible; AIWebScraper/1.0; +https://github.com)"
MAX_REDIRECTS = 5
NOISE_TAGS = ["script", "style", "noscript", "template", "svg", "canvas", "iframe",
              "nav", "header", "footer", "aside", "form", "button", "input", "select"]
BLOCK_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "pre", "td", "th", "dd", "dt", "figcaption"]


class ScrapeError(Exception):
    """A problem the user can fix or should know about; the message is safe to show."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class Page:
    url: str
    title: str
    text: str
    truncated: bool


def normalize_url(raw: str) -> str:
    raw = raw.strip()
    if not raw:
        raise ScrapeError("Please enter a URL.")
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw):
        raw = "https://" + raw
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ScrapeError("Only http and https URLs are supported.")
    if not parsed.hostname:
        raise ScrapeError("That doesn't look like a valid URL.")
    if parsed.username or parsed.password:
        raise ScrapeError("URLs with credentials are not allowed.")
    return raw


async def _ensure_public_host(host: str) -> None:
    """Refuse hosts that resolve to private, loopback or link-local addresses (SSRF guard)."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ScrapeError(f"Couldn't find the site '{host}'. Check the URL.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ScrapeError("That address points to a private network and can't be scraped.")


async def fetch_html(url: str, timeout: float, max_bytes: int) -> tuple[str, str]:
    """Return (final_url, html). Follows redirects by hand so every hop is checked."""
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            await _ensure_public_host(urlparse(url).hostname or "")
            try:
                async with client.stream("GET", url) as resp:
                    if resp.is_redirect and "location" in resp.headers:
                        url = normalize_url(urljoin(url, resp.headers["location"]))
                        continue
                    if resp.status_code >= 400:
                        raise ScrapeError(f"The site responded with HTTP {resp.status_code}.", 502)
                    ctype = resp.headers.get("content-type", "")
                    if ctype and "html" not in ctype and "text/plain" not in ctype:
                        raise ScrapeError(f"That URL isn't a web page (content type: {ctype.split(';')[0]}).")
                    body = bytearray()
                    async for chunk in resp.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            break
                    encoding = resp.encoding or "utf-8"
                    return str(resp.url), bytes(body[:max_bytes]).decode(encoding, errors="replace")
            except httpx.TimeoutException:
                raise ScrapeError("The site took too long to respond.", 504)
            except httpx.HTTPError:
                raise ScrapeError("Couldn't connect to the site.", 502)
    raise ScrapeError("Too many redirects.", 502)


def extract_text(html: str) -> tuple[str, str]:
    """Return (title, main_text) from raw HTML."""
    soup = BeautifulSoup(html, "lxml")
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    og = soup.find("meta", attrs={"property": "og:title"})
    if not title and og and og.get("content"):
        title = og["content"].strip()

    for tag in soup(NOISE_TAGS):
        tag.decompose()

    # Prefer the page's main content area when it has one.
    root = soup.find("article") or soup.find("main") or soup.find(attrs={"role": "main"}) or soup.body or soup
    blocks = []
    for el in root.find_all(BLOCK_TAGS):
        # Skip blocks nested in another block we already take (e.g. <p> inside <li>).
        if el.find_parent(BLOCK_TAGS):
            continue
        text = " ".join(el.get_text(" ", strip=True).split())
        if len(text) >= 3:
            blocks.append(text)
    if not blocks:  # pages without semantic tags: fall back to all visible text
        blocks = [" ".join(line.split()) for line in root.get_text("\n").splitlines() if line.strip()]

    # Drop repeated lines (cookie banners, menus repeated in the body).
    seen, unique = set(), []
    for b in blocks:
        if b not in seen:
            seen.add(b)
            unique.append(b)
    return title, "\n".join(unique)


async def scrape(raw_url: str, timeout: float, max_bytes: int, max_chars: int) -> Page:
    url = normalize_url(raw_url)
    final_url, html = await fetch_html(url, timeout, max_bytes)
    title, text = extract_text(html)
    if len(text) < 100:
        raise ScrapeError(
            "Couldn't find enough readable text on that page. It may need JavaScript to render.", 422
        )
    truncated = len(text) > max_chars
    return Page(url=final_url, title=title, text=text[:max_chars], truncated=truncated)
