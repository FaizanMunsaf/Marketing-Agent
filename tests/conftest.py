"""Shared fixtures. No network, no Ollama, no real email: everything external is faked."""
import os
import sys
import tempfile
from pathlib import Path

# Settings are read at import time, so set the environment first.
_TMP = tempfile.mkdtemp(prefix="marketing-agent-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["SEND_EMAILS_ENABLED"] = "false"
os.environ["RESEND_API_KEY"] = ""
os.environ["EMAIL_REDIRECT_TO"] = ""
os.environ["SERP_API_KEY"] = "test-key"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from langchain_core.runnables import RunnableLambda  # noqa: E402

import mcp_server.server as server  # noqa: E402

PAGES = {
    "https://acme-skin.example": (
        "<html><head><title>Acme Skin</title><style>.x{}</style></head><body>"
        "<h1>Acme Skin</h1><p>Organic skincare shop. Support by email only, 48h replies.</p>"
        '<a href="mailto:hello@acme-skin.example">Contact</a> <img src="logo@2x.png"></body></html>'
    ),
    "https://tiny-blog.example": "<html><title>Tiny Blog</title><body>A personal blog.</body></html>",
}


class FakeStructuredLLM:
    """Stands in for ChatOllama: with_structured_output(schema) returns canned objects."""

    def __init__(self):
        self.prompts: list[str] = []

    def with_structured_output(self, schema):
        def respond(messages):
            prompt = messages[-1].content
            self.prompts.append(prompt)
            name = schema.__name__
            acme = "Acme" in prompt or "acme" in prompt
            if name == "LeadExtraction":
                if acme:
                    return schema(company="Acme Skin", website="", email="hello@acme-skin.example",
                                  description="Organic skincare shop")
                return schema(company="Tiny Blog", website="", email="", description="Personal blog")
            if name == "LeadInsights":
                if acme:
                    return schema(score=85, pain_points=["slow email support"],
                                  opportunities=["AI support assistant"])
                return schema(score=20, pain_points=[], opportunities=[])
            if name == "EmailOutput":
                return schema(subject="Faster replies for Acme Skin",
                              body="Hi Acme team, ...", followups=["Day 3 nudge"])
            raise AssertionError(f"unexpected schema {name}")

        return RunnableLambda(respond)


def fake_scrape(url, backend=None, max_chars=None):
    from utils.html_text import html_to_text

    html = PAGES.get(url)
    if html is None:
        return {"success": False, "url": url, "html": "", "title": "", "text": "", "error": "404"}
    title, text = html_to_text(html, max_chars)
    return {"success": True, "url": url, "html": html, "title": title, "text": text, "error": None}


@pytest.fixture
def fake_llm(monkeypatch):
    llm = FakeStructuredLLM()
    monkeypatch.setattr("ds.extractor.lead.get_llm", lambda *a, **k: llm)
    monkeypatch.setattr("ds.extractor.email.get_llm", lambda *a, **k: llm)
    return llm


@pytest.fixture
def fake_web(monkeypatch):
    calls = {"search": []}

    def fake_get_urls(query, num_results=10):
        calls["search"].append(query)
        return list(PAGES)[:num_results]

    monkeypatch.setattr(server, "get_urls", fake_get_urls)
    monkeypatch.setattr(server, "scrape_site", fake_scrape)
    return calls


@pytest.fixture
def resend_calls(monkeypatch):
    """Records attempted real sends instead of calling Resend."""
    sent = []
    import utils.send_email as send_mod

    monkeypatch.setattr(send_mod.resend.Emails, "send", lambda params: sent.append(params) or {"id": "re_test"})
    return sent
