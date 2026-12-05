# Türkçe Metin Analiz Ajanı (MCP Tabanlı Agentic AI)

Doğal dildeki isteklere göre metinler üzerinde **duygu analizi, konu sınıflandırma,
bilgi çıkarımı ve metin istatistikleri** yapan, araçlarını **MCP (Model Context Protocol)**
üzerinden kullanan bir AI agent projesi.

Proje iki kısımdan oluşur (ayrıntılar: [PROJE_PLANI.md](PROJE_PLANI.md)):

| Kısım | İçerik | Durum |
|---|---|---|
| 1 | MCP Server + 4 MCP aracı + testler | ✅ Tamamlandı |
| 2 | LLM agent, MCP Client döngüsü, test senaryoları, rapor/sunum | ⏳ Bekliyor |

## Gereksinimler

- Python 3.10+ (geliştirmede 3.12 kullanıldı)
- [uv](https://docs.astral.sh/uv/) (önerilen) — `brew install uv`

## Kurulum

```bash
uv sync
```

`uv` kullanmadan: `python3.12 -m venv .venv && source .venv/bin/activate && pip install "mcp[cli]>=2.3,<3" pytest`

## Proje Yapısı

```
server/
  nlp_tools.py              # Araçların saf Python implementasyonu (MCP'den bağımsız)
  text_analysis_server.py   # MCP Server (MCPServer, stdio) – araçları MCP Tool olarak sunar
scripts/
  inspect_server.py         # MCP Client ile araç keşfi + örnek çağrılar (demo / sağlık kontrolü)
tests/
  test_nlp_tools.py         # Fonksiyon seviyesinde birim testleri
  test_mcp_server.py        # MCP protokolü üzerinden uçtan uca testler
```

## MCP Araçları

| Araç | Parametreler | Açıklama |
|---|---|---|
| `analyze_sentiment` | `text` | Sözlük tabanlı TR/EN duygu analizi (olumlu / olumsuz / nötr / karışık). Türkçe ekler, olumsuzluk ("değil", "beğenmedim", "not good") ve yoğunlaştırıcılar ("çok") desteklenir. Çok cümleli metinlerde cümle bazında etiket döner. |
| `classify_text` | `text`, `categories?` | Anahtar kelime tabanlı konu sınıflandırma: spor, ekonomi, teknoloji, sağlık, siyaset, eğitim, kültür-sanat. Skorlar ve kanıt kelimeleri döner. |
| `extract_information` | `text`, `fields?` | E-posta, telefon, URL, tarih, para tutarı, yüzde, hashtag, mention ve özel isim adaylarını çıkarır. |
| `text_statistics` | `text`, `top_n?` (1-50) | Dil tahmini, kelime/cümle/karakter sayıları, ortalamalar, sözcük çeşitliliği, en sık anahtar kelimeler. |

Araçlar harici bir model veya API kullanmaz; tamamen yerel çalışır.

### Hata yönetimi

Geçersiz girdiler (boş metin, 20.000 karakterden uzun metin, geçersiz kategori/alan adı,
aralık dışı `top_n`, eksik parametre) MCP sonucunda `is_error=true` ve **açıklayıcı bir
mesajla** döner (ör. `Geçersiz alan(lar): adres. Geçerli alanlar: dates, emails, ...`).
Böylece agent hatayı okuyup düzeltilmiş argümanlarla yeniden deneyebilir.

## Çalıştırma

MCP Server'ı stdio üzerinden başlatmak (normalde agent tarafından alt süreç olarak başlatılır):

```bash
uv run python -m server.text_analysis_server
```

Araç keşfi ve örnek çağrıları MCP Client ile terminalde görmek:

```bash
uv run python scripts/inspect_server.py
```

MCP Inspector (web arayüzü, Node.js gerekir) ile denemek:

```bash
uv run mcp dev server/text_analysis_server.py
```

## Testler

```bash
uv run pytest -v
```

- `tests/test_nlp_tools.py`: her aracın doğruluk ve hata durumları.
- `tests/test_mcp_server.py`: sunucuyu gerçek bir alt süreç olarak başlatıp MCP üzerinden
  `list_tools` (araç keşfi) ve `call_tool` (başarılı ve hatalı çağrılar) testleri.
