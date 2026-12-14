# Türkçe Metin Analiz Ajanı (MCP Tabanlı Agentic AI)

Doğal dildeki isteklere göre metinler üzerinde **duygu analizi, konu sınıflandırma,
bilgi çıkarımı ve metin istatistikleri** yapan, araçlarını **MCP (Model Context Protocol)**
üzerinden kullanan bir AI agent projesi.

Proje iki kısımdan oluşur (ayrıntılar: [PROJE_PLANI.md](PROJE_PLANI.md)):

| Kısım | İçerik | Durum |
|---|---|---|
| 1 | MCP Server + 4 MCP aracı + testler | ✅ Tamamlandı |
| 2 | LLM agent (Ollama / Gemini), MCP Client döngüsü, test senaryoları | ✅ Tamamlandı |

## Gereksinimler

- Python 3.10+ (geliştirmede 3.12 kullanıldı)
- [uv](https://docs.astral.sh/uv/) (önerilen) — `brew install uv`
- Agent için bir LLM: [Ollama](https://ollama.com) (yerel, varsayılan) veya Gemini API anahtarı (bkz. [LLM ayarları](#llm-ayarları-env)).
  MCP Server ve testler LLM olmadan çalışır.

## Kurulum

```bash
uv sync
```

`uv` kullanmadan: `python3.12 -m venv .venv && source .venv/bin/activate && pip install "mcp[cli]>=2.3,<3" google-genai ollama python-dotenv pytest`

### LLM ayarları (.env)

Agent iki LLM sağlayıcısını destekler; seçim `.env` içindeki `LLM_PROVIDER` ile yapılır.
Ayarlar ve anahtarlar kaynak koda gömülmez:

```bash
cp .env.example .env
```

| Değişken | Açıklama |
|---|---|
| `LLM_PROVIDER` | `ollama` (varsayılan, yerel) veya `gemini` |
| `OLLAMA_MODEL` / `OLLAMA_FALLBACK_MODEL` | Ana / yedek yerel model (varsayılan `qwen3.5:9b-q4_K_M` / `qwen3.5:4b-q4_K_M`) |
| `OLLAMA_NUM_CTX` | Context penceresi, token (varsayılan `16384`; Ollama'nın kendi varsayılanı 4096 birkaç istekten sonra doluyor) |
| `GEMINI_API_KEY` | Yalnızca Gemini için (https://aistudio.google.com/apikey) |
| `GEMINI_MODEL` / `GEMINI_FALLBACK_MODEL` | Ana / yedek Gemini modeli |

**Ollama (önerilen, kota yok):** [Ollama](https://ollama.com)'yı kurun ve modelleri indirin:

```bash
ollama pull qwen3.5:9b-q4_K_M
ollama pull qwen3.5:4b-q4_K_M
```

9B model 8 GB VRAM'li bir GPU'ya (ör. RTX 4060) sığar. Qwen'in düşünme modu kapalıdır (`think=False`),
böylece her adım birkaç saniye sürer. Gemini'nin ücretsiz katmanı günlük istek sınırı nedeniyle demo için kısıtlıdır.

## Proje Yapısı

```
server/
  nlp_tools.py              # Araçların saf Python implementasyonu (MCP'den bağımsız)
  text_analysis_server.py   # MCP Server (MCPServer, stdio) – araçları MCP Tool olarak sunar
agent/
  agent.py                  # MCP Client + LLM (Ollama/Gemini) + ReAct döngüsü (run_agent)
  main.py                   # Terminal arayüzü (input döngüsü)
scripts/
  inspect_server.py         # MCP Client ile araç keşfi + örnek çağrılar (demo / sağlık kontrolü)
  run_scenarios.py          # 6 test senaryosunu çalıştırıp results/scenarios.md'yi üretir
results/
  scenarios.md              # Senaryo sonuç tablosu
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

## Agent'ı Çalıştırma (Kısım 2)

```bash
uv run python -m agent.main
```

Komutlar: `yeni` geçmişi sıfırlar (yeni konuşma), `q` çıkar.

Agent başlarken MCP Server'ı alt süreç olarak (stdio) başlatır, `list_tools` ile araçları keşfeder
ve LLM'e tool şeması olarak verir. Her adımda çağrılan araç, argümanları ve dönen sonuç yazdırılır:

```
Siz: Şu yorumun duygusu ne? "Ürün harika, çok memnunum."
[adım 1] → analyze_sentiment({"text": "Ürün harika, çok memnunum."})
[adım 1] ← {"label": "olumlu", "score": 1.0, ...}

Ajan: Yorumun duygusu olumlu.
(adım: 2, çağrılan araçlar: analyze_sentiment)
```

### Agent döngüsü

1. Kullanıcı mesajı konuşma geçmişine eklenir, LLM'e geçmiş + araç şemaları gönderilir.
2. LLM araç isterse araç **MCP `call_tool`** ile çağrılır, sonuç LLM'e geri verilir, LLM tekrar karar verir.
3. LLM araç istemezse cevabı nihai cevaptır (görev tamam). En fazla 8 adım (`MAX_STEPS`).
4. State: konuşma geçmişi (istekler arasında korunur) + çağrılan araçlar listesi (araç, argüman, sonuç, `is_error`).
   Context'in dolmaması için geçmişte yalnızca son 3 kullanıcı isteği ve onlara ait araç mesajları tutulur
   (`HISTORY_TURNS`); kesim her zaman bir isteğin başından yapılır, araç sonucu çağrısından ayrılmaz.
   Ollama cevabı context sınırı yüzünden kesilirse (`done_reason="length"`) veya boş gelirse kullanıcıya uyarı verilir.
5. Hata yönetimi: `is_error=true` dönen sonuç LLM'e hata olarak iletilir, LLM argümanı
   düzeltip tekrar deneyebilir. 429 (rate limit), 503 (model yoğun) hatalarında ve zaman aşımında
   (Gemini 60 sn, Ollama 180 sn) 5/10 sn bekleyip yeniden denenir; yine başarısız olursa yedek modele
   (`*_FALLBACK_MODEL`) geçilir. Diğer LLM ve MCP bağlantı hataları (ör. Ollama çalışmıyor)
   yakalanıp kullanıcıya mesaj olarak gösterilir.
6. Küçük yerel modeller için: Ollama'ya giden şemalarda isteğe bağlı parametrelerin `anyOf: [X, null]`
   yapısı `X`'e sadeleştirilir ve liste beklenen parametre string gelirse listeye çevrilir
   (Qwen aksi halde `"fields": "emails"` gönderebiliyor).

### Test senaryoları

```bash
uv run python scripts/run_scenarios.py
```

6 senaryoyu (tek araç, çoklu araç, ara sonuca göre karar, araçsız istek, başarısız çağrı ve tekrar deneme, geçersiz kullanıcı isteği) çalıştırır
ve sonuç tablosunu (her senaryonun süresiyle birlikte) [results/scenarios.md](results/scenarios.md) dosyasına yazar.

## MCP Server'ı Ayrıca Çalıştırma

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

52 test, LLM gerektirmez:

- `tests/test_nlp_tools.py`: her aracın doğruluk ve hata durumları.
- `tests/test_mcp_server.py`: sunucuyu gerçek bir alt süreç olarak başlatıp MCP üzerinden
  `list_tools` (araç keşfi) ve `call_tool` (başarılı ve hatalı çağrılar) testleri.
