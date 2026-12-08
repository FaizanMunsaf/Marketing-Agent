"""MCP server tools, called through a real MCP client session (in memory)."""
import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from config.settings import settings
from mcp_server.server import mcp

EXPECTED_TOOLS = {
    "search_web", "scrape_website", "extract_lead", "find_emails", "score_lead",
    "draft_cold_email", "save_lead", "get_lead", "list_leads", "send_email",
}


async def call(name, args):
    async with create_connected_server_and_client_session(mcp) as session:
        result = await session.call_tool(name, args)
    return result


async def test_lists_all_tools_with_schemas():
    async with create_connected_server_and_client_session(mcp) as session:
        tools = (await session.list_tools()).tools
    by_name = {t.name: t for t in tools}
    assert set(by_name) == EXPECTED_TOOLS
    for tool in tools:
        assert tool.description, tool.name
        assert tool.inputSchema["type"] == "object"
    assert by_name["send_email"].inputSchema["required"] == ["to", "subject", "body"]
    assert "DRY RUN" in by_name["send_email"].description


async def test_search_web(fake_web):
    result = await call("search_web", {"query": "skincare shops", "num_results": 5})
    assert not result.isError
    assert result.structuredContent["urls"][0] == "https://acme-skin.example"
    assert fake_web["search"] == ["skincare shops"]


async def test_search_web_rejects_bad_input(fake_web):
    result = await call("search_web", {"query": "x", "num_results": 999})
    assert result.isError


async def test_scrape_website_returns_text_and_emails(fake_web):
    result = await call("scrape_website", {"url": "https://acme-skin.example"})
    data = result.structuredContent
    assert data["title"] == "Acme Skin"
    assert ".x{}" not in data["text"] and "Organic skincare" in data["text"]
    assert data["emails"] == ["hello@acme-skin.example"]  # logo@2x.png filtered out


async def test_scrape_website_error_is_reported(fake_web):
    result = await call("scrape_website", {"url": "https://missing.example"})
    assert result.isError
    assert "404" in result.content[0].text


async def test_find_emails_ranks_same_domain_first():
    result = await call("find_emails", {
        "content": "x@gmail.com, sales@acme.com", "website": "https://www.acme.com"})
    assert result.structuredContent == {"emails": ["sales@acme.com", "x@gmail.com"], "best": "sales@acme.com"}


async def test_extract_lead_uses_llm(fake_llm):
    result = await call("extract_lead", {"content": "Acme Skin organic", "url": "https://acme-skin.example"})
    data = result.structuredContent
    assert data["company"] == "Acme Skin"
    assert data["website"] == "https://acme-skin.example"  # filled from url when LLM leaves it blank
    assert "Acme Skin organic" in fake_llm.prompts[-1]


async def test_score_lead(fake_llm):
    result = await call("score_lead", {"company": "Acme Skin", "content": "slow support"})
    assert result.structuredContent["score"] == 85


async def test_draft_cold_email(fake_llm):
    result = await call("draft_cold_email", {
        "company": "Acme Skin", "pain_points": ["slow support"], "opportunities": ["AI assistant"]})
    assert result.structuredContent["subject"] == "Faster replies for Acme Skin"
    assert "slow support" in fake_llm.prompts[-1]


async def test_save_get_and_list_leads():
    saved = (await call("save_lead", {
        "company": "Acme Skin", "website": "https://acme-skin.example",
        "email": "hello@acme-skin.example", "score": 85, "status": "email_drafted"})).structuredContent
    fetched = (await call("get_lead", {"lead_id": saved["id"]})).structuredContent
    assert fetched == saved
    listed = (await call("list_leads", {"limit": 500})).structuredContent["result"]
    assert saved["id"] in [lead["id"] for lead in listed]


async def test_get_lead_unknown_id_is_error():
    assert (await call("get_lead", {"lead_id": "nope"})).isError


async def test_send_email_is_dry_run_by_default(resend_calls):
    result = await call("send_email", {"to": "a@b.com", "subject": "Hi", "body": "Hello"})
    assert result.structuredContent["status"] == "dry_run"
    assert resend_calls == []


async def test_send_email_sends_only_when_enabled(resend_calls, monkeypatch):
    monkeypatch.setattr(settings, "send_emails_enabled", True)
    monkeypatch.setattr(settings, "resend_api_key", "test")
    monkeypatch.setattr(settings, "email_redirect_to", "me@example.com")
    result = await call("send_email", {"to": "a@b.com", "subject": "Hi", "body": "Hello"})
    assert result.structuredContent == {
        "status": "sent", "to": "me@example.com", "subject": "Hi", "provider_id": "re_test"}
    assert resend_calls[0]["to"] == "me@example.com"


async def test_send_email_enabled_without_key_fails(resend_calls, monkeypatch):
    monkeypatch.setattr(settings, "send_emails_enabled", True)
    monkeypatch.setattr(settings, "resend_api_key", None)
    result = await call("send_email", {"to": "a@b.com", "subject": "Hi", "body": "Hello"})
    assert result.isError and resend_calls == []
