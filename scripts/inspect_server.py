"""MCP Server sağlık kontrolü / demo.

Sunucuyu stdio üzerinden alt süreç olarak başlatır, MCP protokolü ile araçları
keşfeder (list_tools) ve her aracı örnek bir girdiyle çağırır (call_tool).
Son olarak bilinçli olarak hatalı bir çağrı yaparak hata yönetimini gösterir.

Çalıştırma:
    uv run python scripts/inspect_server.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent

SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "server.text_analysis_server"],
    cwd=str(ROOT),
)

SAMPLE_CALLS = [
    ("analyze_sentiment", {"text": "Ürün harika ama kargo çok yavaştı. Bir daha sipariş vermem, hiç memnun değilim."}),
    ("classify_text", {"text": "Merkez Bankası faiz oranını yüzde 45'te sabit tuttu, borsa günü yükselişle kapattı."}),
    ("extract_information", {
        "text": "Başvurular 15 Mart 2025'e kadar destek@ornek.com adresine yapılabilir. "
                "Ücret 1.250 TL, erken kayıtta %20 indirim. Ayrıntılar: https://ornek.com/kayit",
    }),
    ("text_statistics", {"text": "Yapay zeka hızla gelişiyor. Yapay zeka modelleri artık kod da yazabiliyor.", "top_n": 5}),
    # Hata yönetimi gösterimi: boş metin ve geçersiz alan adı
    ("analyze_sentiment", {"text": "   "}),
    ("extract_information", {"text": "Merhaba", "fields": ["adres"]}),
]


def _result_payload(result) -> object:
    if result.structured_content is not None:
        return result.structured_content
    return "\n".join(getattr(c, "text", str(c)) for c in result.content)


async def main() -> None:
    async with stdio_client(SERVER) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"Bağlanıldı: {init.server_info.name} (protokol {init.protocol_version})\n")

            tools = (await session.list_tools()).tools
            print(f"Keşfedilen araçlar ({len(tools)}):")
            for tool in tools:
                params = ", ".join(tool.input_schema.get("properties", {}))
                first_line = (tool.description or "").strip().splitlines()[0]
                print(f"  - {tool.name}({params}): {first_line}")
            print()

            for name, args in SAMPLE_CALLS:
                print(f">>> call_tool {name} {json.dumps(args, ensure_ascii=False)[:100]}")
                result = await session.call_tool(name, args)
                status = "HATA" if result.is_error else "OK"
                payload = _result_payload(result)
                text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2)
                print(f"<<< [{status}]\n{text}\n")


if __name__ == "__main__":
    asyncio.run(main())
