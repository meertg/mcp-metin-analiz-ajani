# MCP Tabanlı Agentic AI – Türkçe Metin Analiz Ajanı

Kaynak: `MCP_Agentic_AI_Proje_Onerisi.pdf`

## Proje Konusu

Kullanıcının doğal dilde verdiği istekleri anlayıp, metinler üzerinde **duygu analizi,
konu sınıflandırma, bilgi çıkarımı ve metin istatistikleri** yapan, MCP protokolü
üzerinden araç kullanan bir **Metin Analiz Ajanı** (Türkçe ağırlıklı, İngilizce destekli).

Örnek istekler:
- "Şu müşteri yorumunun duygusu ne?" → tek araç
- "Bu haberin konusu ne ve içindeki tarih/tutarları çıkar." → birden fazla araç
- "Bu yorumlardan olumsuz olanların içindeki e-posta adreslerini bul." → ara sonuca göre karar
- "MCP nedir?" → araç gerekmez
- Boş metin / geçersiz alan adı → başarısız araç çağrısı ve hata yönetimi

Projeyi iki kısma ayırıyoruz:

---

## KISIM 1 – MCP Server ve MCP Araçları  ✅ (tamamlandı)

Amaç: LLM'den bağımsız, MCP protokolü üzerinden erişilebilen, test edilmiş bir
MCP Server. (Değerlendirmede %20 ağırlıklı "MCP Server geliştirilmesi ve araç tasarımı".)

### Kapsam
1. Proje iskeleti: `pyproject.toml` (uv, Python 3.12), klasör yapısı, `.gitignore`.
2. Saf Python NLP fonksiyonları (`server/nlp_tools.py`) – harici model/API gerekmez:
   - `analyze_sentiment` – sözlük tabanlı TR/EN duygu analizi, olumsuzluk ("değil", "not") ve
     yoğunlaştırıcı ("çok", "very") desteği, Türkçe ek toleransı (kök eşleşmesi).
   - `classify_text` – anahtar kelime tabanlı konu sınıflandırma
     (spor, ekonomi, teknoloji, sağlık, siyaset, eğitim, kültür-sanat).
   - `extract_information` – e-posta, telefon, URL, tarih, para tutarı, yüzde, hashtag,
     mention ve özel isim adaylarının çıkarımı; istenen alanlar seçilebilir.
   - `text_statistics` – kelime/cümle/karakter sayıları, dil tahmini, en sık anahtar kelimeler,
     ortalama kelime/cümle uzunluğu.
3. MCP Server (`server/text_analysis_server.py`) – MCP Python SDK 2.x `MCPServer` (eski adıyla FastMCP) ile stdio üzerinden 4 aracı sunar.
   Açıklayıcı tool description'ları ve parametre şemaları (LLM'in doğru araç seçimi için önemli).
4. Hata yönetimi (sunucu tarafı): boş metin, çok uzun metin, geçersiz alan/kategori adı →
   anlamlı hata mesajı ile `isError=true` MCP sonucu.
5. Testler:
   - `tests/test_nlp_tools.py` – fonksiyon seviyesinde birim testleri (pytest).
   - `tests/test_mcp_server.py` – gerçek MCP Client (stdio) ile sunucuya bağlanıp
     **araç keşfi (`list_tools`)** ve **araç çağrısı (`call_tool`)**, hata durumu dahil.
6. `scripts/inspect_server.py` – sunucuyu MCP üzerinden keşfedip her aracı örnek girdiyle
   çağıran, terminalde sonuçları gösteren küçük demo/sağlık kontrolü aracı.
7. README (Kısım 1 bölümü): kurulum, sunucuyu çalıştırma, testleri çalıştırma.

### Kısım 1 bitti sayılma kriteri
- `uv run pytest` tamamen geçer.
- `uv run python scripts/inspect_server.py` 4 aracı keşfeder ve her birini MCP üzerinden çağırır.

---

## KISIM 2 – AI Agent, Test Senaryoları ve Teslim Çıktıları  🔄 (kod tamamlandı; PDF rapor ve sunum kaldı)

### Kapsam
1. ✅ LLM entegrasyonu (Ollama/Qwen yerel varsayılan, Gemini ikinci sağlayıcı; model seçimi, API anahtarı `.env` ile; kaynak koda gömülmez).
2. ✅ MCP Client entegrasyonu: agent başlarken sunucuyu stdio ile başlatır,
   `list_tools` ile araçları keşfeder ve LLM'e tool şeması olarak verir.
3. ✅ Agent döngüsü (ReAct tarzı): planlama → dinamik araç seçimi → MCP üzerinden çağrı →
   gözlem → yeni karar → görev tamam mı? (Termination, maksimum adım sınırı).
4. ✅ State management: konuşma geçmişi, çağrılan araçlar, ara sonuçlar, adım sayacı.
5. ✅ Agent tarafı hata yönetimi: başarısız araç çağrısı, geçersiz argüman, tekrar deneme,
   LLM/MCP bağlantı hataları.
6. ✅ Terminal arayüzü: hangi aracın hangi argümanla çağrıldığı ve dönen sonucun canlı gösterimi
   (demo gereksinimi).
7. ✅ En az 5 test senaryosu (tek araç, çoklu araç, ara sonuca göre karar, araçsız istek,
   başarısız çağrı/geçersiz istek) + sonuç tablosu ve değerlendirme.
8. Teslim çıktıları: ✅ README, ✅ bağımlılıklar (pyproject.toml) · ⏳
   en fazla 5 sayfalık PDF rapor, en fazla 3 slaytlık sunum, demo senaryosu.
