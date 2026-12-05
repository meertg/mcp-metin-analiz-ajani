"""Metin Analiz MCP Server.

`server/nlp_tools.py` içindeki fonksiyonları MCP Tool olarak sunar.
Varsayılan taşıma katmanı stdio'dur; agent (MCP Client) bu sunucuyu alt süreç
olarak başlatıp MCP protokolü üzerinden araçları keşfeder ve çağırır.

Çalıştırma:
    uv run python -m server.text_analysis_server
    uv run mcp dev server/text_analysis_server.py   # MCP Inspector ile test
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

# `mcp dev server/text_analysis_server.py` gibi doğrudan dosya yolu ile
# çalıştırıldığında da `server` paketinin bulunabilmesi için.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

from server import nlp_tools  # noqa: E402

# stdio taşımasında stdout protokole ayrılmıştır; loglar stderr'e yazılır.
logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                    format="[metin-analiz-server] %(levelname)s %(message)s")
log = logging.getLogger(__name__)

mcp = MCPServer(
    "metin-analiz",
    instructions=(
        "Türkçe (ve İngilizce) metinler için analiz araçları sunar: duygu analizi, "
        "konu sınıflandırma, bilgi çıkarımı ve metin istatistikleri. Araçlar analiz "
        "edilecek metni 'text' parametresinde bekler."
    ),
)



def _run(fn, *args):
    """Aracı çalıştırır; beklenen girdi hatalarını (ValueError) ToolError'a çevirir.

    Böylece hata mesajı MCP sonucunda (`is_error=True`) istemciye/LLM'e ulaşır ve
    agent hatayı okuyup düzeltilmiş argümanlarla yeniden deneyebilir.
    """
    try:
        return fn(*args)
    except ValueError as exc:
        log.info("%s geçersiz girdi: %s", fn.__name__, exc)
        raise ToolError(str(exc)) from exc


TextParam = Annotated[
    str,
    Field(description=f"Analiz edilecek metin (boş olamaz, en fazla {nlp_tools.MAX_TEXT_LENGTH} karakter)."),
]


@mcp.tool(structured_output=True)
def analyze_sentiment(text: TextParam) -> dict[str, Any]:
    """Metnin duygu durumunu analiz eder (olumlu / olumsuz / nötr / karışık).

    Sözlük tabanlıdır; Türkçe ekleri, olumsuzluk ("değil", "beğenmedim", "not good")
    ve yoğunlaştırıcıları ("çok", "very") dikkate alır.
    Döndürür: label, score (-1..1), confidence, duygu kelimeleri ve metin birden fazla
    cümleden oluşuyorsa her cümlenin ayrı duygu etiketi ('sentences').
    Müşteri yorumu, geri bildirim, sosyal medya mesajı gibi metinlerin olumlu mu
    olumsuz mu olduğunu öğrenmek veya olumsuz cümleleri bulmak için kullanın.
    """
    log.info("analyze_sentiment çağrıldı (%d karakter)", len(text or ""))
    return _run(nlp_tools.analyze_sentiment, text)


@mcp.tool(structured_output=True)
def classify_text(
    text: TextParam,
    categories: Annotated[
        list[str] | None,
        Field(description=(
            "İsteğe bağlı: yalnızca bu kategoriler arasında sınıflandır. "
            f"Geçerli değerler: {', '.join(nlp_tools.VALID_CATEGORIES)}. "
            "Boş bırakılırsa tüm kategoriler kullanılır."
        )),
    ] = None,
) -> dict[str, Any]:
    """Metnin konusunu belirler (haber, makale, paragraf vb.).

    Kategoriler: spor, ekonomi, teknoloji, sağlık, siyaset, eğitim, kültür-sanat.
    Döndürür: top_category, confidence (0..1), her kategorinin skoru ve
    karara yol açan anahtar kelimeler (evidence). Hiçbir anahtar kelime bulunmazsa
    top_category = "belirsiz" olur.
    """
    log.info("classify_text çağrıldı (categories=%s)", categories)
    return _run(nlp_tools.classify_text, text, categories)


@mcp.tool(structured_output=True)
def extract_information(
    text: TextParam,
    fields: Annotated[
        list[str] | None,
        Field(description=(
            "İsteğe bağlı: çıkarılacak bilgi türleri. "
            f"Geçerli değerler: {', '.join(nlp_tools.VALID_FIELDS)}. "
            "Boş bırakılırsa hepsi çıkarılır."
        )),
    ] = None,
) -> dict[str, Any]:
    """Metinden yapılandırılmış bilgi çıkarır.

    Desteklenen alanlar: emails (e-posta), phones (telefon), urls (web adresi),
    dates (tarih), money (para tutarı), percentages (yüzde), hashtags, mentions
    (@kullanıcı) ve proper_nouns (kişi/yer/kurum adı adayları).
    Döndürür: alan bazında bulunan değerler ('extracted'), sayıları ve toplam.
    """
    log.info("extract_information çağrıldı (fields=%s)", fields)
    return _run(nlp_tools.extract_information, text, fields)


@mcp.tool(structured_output=True)
def text_statistics(
    text: TextParam,
    top_n: Annotated[
        int,
        Field(description="Döndürülecek en sık anahtar kelime sayısı (1-50).", ge=1, le=50),
    ] = 10,
) -> dict[str, Any]:
    """Metnin istatistiklerini hesaplar ve anahtar kelimelerini çıkarır.

    Döndürür: dil tahmini (tr/en), karakter/kelime/benzersiz kelime/cümle sayıları,
    ortalama kelime ve cümle uzunluğu, sözcük çeşitliliği ve stopword'ler çıkarılmış
    en sık geçen anahtar kelimeler. Metnin uzunluğu, yapısı veya ana kelimeleri
    sorulduğunda kullanın.
    """
    log.info("text_statistics çağrıldı (top_n=%s)", top_n)
    return _run(nlp_tools.text_statistics, text, top_n)


def main() -> None:
    log.info("Metin Analiz MCP Server başlatılıyor (stdio)")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
