"""6 test senaryosunu agent ile çalıştırır, sonucu results/scenarios.md'ye tablo olarak yazar.

Çalıştırma:
    uv run python scripts/run_scenarios.py
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent.agent import connect_mcp, discover_tools, make_llm, run_agent  # noqa: E402

SCENARIOS = [
    ("1. Tek araç",
     "Şu müşteri yorumunun duygusu ne? \"Ürün beklediğimden çok daha kaliteli çıktı, kesinlikle tavsiye ederim.\""),
    ("2. Çoklu araç",
     "Bu haberin konusu ne ve içindeki tarih ile tutarları çıkar: \"Merkez Bankası 12 Mart 2025'te faizi "
     "yüzde 45'te sabit tuttu. Borsa günü 250 milyon TL işlem hacmiyle yükselişle kapattı.\""),
    ("3. Ara sonuca göre karar",
     "Bu yorumların duygusunu analiz et. Olumsuz olanların konusunu classify_text ile belirle, "
     "olumlulara başka araç çağırma.\n"
     "Yorum 1: \"Yeni telefonun yazılım güncellemesi harika, uygulamalar çok hızlı açılıyor.\"\n"
     "Yorum 2: \"Hastanede randevu sistemi berbat, doktor muayenesi için üç saat bekledim.\"\n"
     "Yorum 3: \"Maçta hakem rezaletti, takımımız haksız bir penaltıyla kaybetti.\""),
    ("4. Araçsız istek",
     "MCP (Model Context Protocol) nedir? Kısaca açıkla."),
    ("5. Hatalı istek / başarısız çağrı",
     "Şu metindeki en sık geçen 100 anahtar kelimeyi text_statistics ile listele: "
     "\"Yapay zeka eğitimde hızla yaygınlaşıyor. Öğretmenler yapay zeka araçlarıyla ders planı hazırlıyor, "
     "öğrenciler ise yapay zeka destekli uygulamalarla pratik yapıyor.\""),
    # Beklenen: araç hata verir, agent geçersiz alanı ve geçerli alanları açıklar; kullanıcının
    # açık talimatıyla çelişeceği için başka alanla tekrar denemeye zorlamaz.
    ("6. Geçersiz kullanıcı isteği",
     "Şu metinden 'adres' alanını çıkar (extract_information aracında fields olarak 'adres' kullan): "
     "\"Ofisimiz Kadıköy'de, bize info@firma.com üzerinden yazabilirsiniz.\""),
]


def cell(text: str, limit: int = 250) -> str:
    """Markdown tablo hücresi için metni tek satıra indirir ve kısaltır."""
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if len(text) <= limit else text[:limit] + " …"


async def main() -> None:
    load_dotenv(ROOT / ".env")
    try:
        llm = make_llm()
    except RuntimeError as e:
        sys.exit(str(e))
    models = " → ".join(llm["models"])  # ana → yedek (çalışma sırasında sıra değişebilir)
    rows = []

    async with connect_mcp() as session:
        mcp_tools = await discover_tools(session)
        for name, request in SCENARIOS:
            print(f"\n=== {name} ===\nİstek: {request}")
            history = []  # her senaryo bağımsız bir konuşma
            start = time.perf_counter()
            result = await run_agent(session, llm, mcp_tools, history, request)
            elapsed = time.perf_counter() - start
            print(f"Cevap: {result['answer']}\nSüre: {elapsed:.1f} sn")

            tools = ", ".join(
                f"{c['tool']} ✗" if c["is_error"] else c["tool"] for c in result["tool_calls"]
            ) or "— (araç yok)"
            rows.append(f"| {name} | {cell(request, 150)} | {tools} | {cell(result['answer'])} | {elapsed:.1f} sn |")

    out = ROOT / "results" / "scenarios.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        f"# Test Senaryoları\n\nLLM: {llm['provider']} – model: `{models}` (ana → yedek) · "
        "✗ = araç `is_error=true` döndü\n\n"
        "| Test | Kullanıcı İsteği | Çağrılan Araçlar | Sonuç | Süre |\n|---|---|---|---|---|\n"
        + "\n".join(rows) + "\n",
        encoding="utf-8",
    )
    print(f"\nSonuçlar yazıldı: {out}")


if __name__ == "__main__":
    asyncio.run(main())
