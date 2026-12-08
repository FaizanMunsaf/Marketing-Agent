"""Fetch a web page. Playwright (renders JavaScript) with a plain-HTTP fallback.

SCRAPER_BACKEND=auto (default) tries Playwright first and falls back to httpx
if the browser is missing or the page fails to load.
"""
import httpx

from config.settings import settings
from utils.html_text import html_to_text

_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; Marketing-Agent/1.0)"}


def _scrape_playwright(url: str) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url, timeout=20000)
            return page.content()
        finally:
            browser.close()


def _scrape_httpx(url: str) -> str:
    resp = httpx.get(url, headers=_HEADERS, timeout=20, follow_redirects=True)
    resp.raise_for_status()
    return resp.text


def scrape_site(url: str, backend: str | None = None, max_chars: int | None = None) -> dict:
    """Return {"success", "url", "html", "title", "text", "error"} (never raises)."""
    backend = backend or settings.scraper_backend
    max_chars = max_chars or settings.scrape_max_chars
    order = {"playwright": ["playwright"], "httpx": ["httpx"]}.get(backend, ["playwright", "httpx"])

    errors = []
    for name in order:
        try:
            html = _scrape_playwright(url) if name == "playwright" else _scrape_httpx(url)
            title, text = html_to_text(html, max_chars=max_chars)
            return {"success": True, "url": url, "html": html, "title": title, "text": text, "error": None}
        except Exception as e:  # noqa: BLE001 - report any failure to the caller
            errors.append(f"{name}: {e}")

    return {"success": False, "url": url, "html": "", "title": "", "text": "", "error": "; ".join(errors)}
