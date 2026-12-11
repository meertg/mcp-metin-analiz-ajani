"""Terminal arayüzü: sade bir input döngüsü.

Çalıştırma:
    uv run python -m agent.main
Çıkmak için: q, exit veya Ctrl+C · Geçmişi sıfırlamak için: yeni
"""

from __future__ import annotations

import asyncio

from dotenv import load_dotenv

from agent.agent import connect_mcp, discover_tools, make_llm, run_agent


async def main() -> None:
    load_dotenv()
    try:
        llm = make_llm()
    except RuntimeError as e:
        print(e)
        return

    try:
        async with connect_mcp() as session:
            mcp_tools = await discover_tools(session)
            print(f"LLM: {llm['provider']} – model: {' → yedek: '.join(llm['models'])}")
            print(f"MCP araçları keşfedildi: {', '.join(t.name for t in mcp_tools)}")
            print("Çıkmak için 'q', geçmişi sıfırlamak için 'yeni' yazın.\n")

            history = []  # konuşma geçmişi istekler arasında korunur
            while True:
                user_input = input("Siz: ").strip()
                if user_input.lower() in {"q", "exit", "quit"}:
                    break
                if user_input.lower() == "yeni":
                    history.clear()
                    print("(Geçmiş sıfırlandı, yeni konuşma başladı.)\n")
                    continue
                if not user_input:
                    continue
                result = await run_agent(session, llm, mcp_tools, history, user_input)
                print(f"\nAjan: {result['answer']}")
                used = ", ".join(c["tool"] for c in result["tool_calls"]) or "yok"
                print(f"(adım: {result['steps']}, çağrılan araçlar: {used})\n")
    except (KeyboardInterrupt, EOFError):
        pass
    except Exception as e:  # MCP server başlatılamadı / bağlantı koptu
        print(f"MCP bağlantı hatası: {e}")


if __name__ == "__main__":
    asyncio.run(main())
