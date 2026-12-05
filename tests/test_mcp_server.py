"""MCP protokolü üzerinden uçtan uca testler.

Sunucu gerçek bir alt süreç olarak stdio ile başlatılır; testler araç keşfini
(list_tools) ve araç çağrılarını (call_tool) — hata durumları dahil — doğrular.
"""

import asyncio
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "server.text_analysis_server"],
    cwd=str(ROOT),
)
EXPECTED_TOOLS = {"analyze_sentiment", "classify_text", "extract_information", "text_statistics"}


async def _with_session(fn):
    async with stdio_client(SERVER) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)


def run(fn):
    return asyncio.run(_with_session(fn))


def _error_text(result) -> str:
    return " ".join(getattr(c, "text", "") for c in result.content)


def test_tool_discovery():
    async def check(session):
        return (await session.list_tools()).tools

    tools = {t.name: t for t in run(check)}
    assert set(tools) == EXPECTED_TOOLS
    for tool in tools.values():
        assert tool.description and len(tool.description) > 30
        assert "text" in tool.input_schema["properties"]
        assert "text" in tool.input_schema.get("required", [])


def test_call_each_tool():
    async def check(session):
        return {
            "sentiment": await session.call_tool("analyze_sentiment", {"text": "Harika bir ürün, çok memnunum."}),
            "classify": await session.call_tool("classify_text", {"text": "Takım derbide üç gol attı."}),
            "extract": await session.call_tool("extract_information",
                                               {"text": "Mail: a@b.com, tutar 100 TL", "fields": ["emails", "money"]}),
            "stats": await session.call_tool("text_statistics", {"text": "Bir iki üç. Dört beş.", "top_n": 3}),
        }

    r = run(check)
    for result in r.values():
        assert not result.is_error
        assert result.structured_content is not None
    assert r["sentiment"].structured_content["label"] == "olumlu"
    assert r["classify"].structured_content["top_category"] == "spor"
    assert r["extract"].structured_content["extracted"] == {"emails": ["a@b.com"], "money": ["100 TL"]}
    assert r["stats"].structured_content["sentence_count"] == 2


@pytest.mark.parametrize("tool,args,expected", [
    ("analyze_sentiment", {"text": "   "}, "boş"),
    ("classify_text", {"text": "maç", "categories": ["magazin"]}, "Geçersiz kategori"),
    ("extract_information", {"text": "merhaba", "fields": ["adres"]}, "Geçersiz alan"),
    ("text_statistics", {"text": "merhaba", "top_n": 500}, "top_n"),
    ("analyze_sentiment", {}, "text"),  # zorunlu parametre eksik
])
def test_tool_errors_are_reported(tool, args, expected):
    async def check(session):
        return await session.call_tool(tool, args)

    result = run(check)
    assert result.is_error
    assert expected in _error_text(result)


def test_unknown_tool():
    async def check(session):
        return await session.call_tool("translate_text", {"text": "merhaba"})

    result = run(check)
    assert result.is_error
