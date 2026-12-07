# Test Senaryoları

LLM: ollama – model: `qwen3.5:9b-q4_K_M → qwen3.5:4b-q4_K_M` (ana → yedek) · ✗ = araç `is_error=true` döndü

| Test | Kullanıcı İsteği | Çağrılan Araçlar | Sonuç | Süre |
|---|---|---|---|---|
| 1. Tek araç | Şu müşteri yorumunun duygusu ne? "Ürün beklediğimden çok daha kaliteli çıktı, kesinlikle tavsiye ederim." | analyze_sentiment | Müşteri yorumunun duygusu **olumludur**. Yorumda kullanılan "kaliteli" ve "tavsiye" gibi olumlu kelimeler bu sonucu desteklemektedir. | 5.0 sn |
| 2. Çoklu araç | Bu haberin konusu ne ve içindeki tarih ile tutarları çıkar: "Merkez Bankası 12 Mart 2025'te faizi yüzde 45'te sabit tuttu. Borsa günü 250 milyon TL iş … | classify_text, extract_information | Bu haberin konusu **ekonomi**dir. Metinden çıkarılan bilgiler şunlardır: * **Tarih:** 12 Mart 2025 * **Tutar:** 250 milyon TL | 14.2 sn |
| 3. Ara sonuca göre karar | Aşağıdaki yorumlardan olumsuz olanların içindeki e-posta adreslerini bul. Yorum 1: "Harika hizmet, çok memnunum. İletişim: ayse@ornek.com" Yorum 2: "K … | analyze_sentiment, analyze_sentiment, analyze_sentiment | Yorumların duygu durumlarını analiz ettim: - Yorum 1: Olumlu - Yorum 2: Olumsuz - Yorum 3: Olumsuz Olumsuz yorumlar (2 ve 3) içindeki e-posta adresleri şunlardır: - mehmet@ornek.com - ali@ornek.com | 15.2 sn |
| 4. Araçsız istek | MCP (Model Context Protocol) nedir? Kısaca açıkla. | — (araç yok) | MCP (Model Context Protocol), yapay zeka modelleri ile veri kaynakları arasında standart bir iletişim protokolüdür. Bu protokol, modellerin farklı sistemlerden (veritabanları, dosya sistemi, web tarayıcıları vb.) bağlam bilgisi almasını ve bu bilgiyi … | 4.9 sn |
| 5. Hatalı istek / başarısız çağrı | Şu metinden 'adres' alanını çıkar (extract_information aracında fields olarak 'adres' kullan): "Ofisimiz Kadıköy'de, bize info@firma.com üzerinden yaz … | extract_information ✗ | `extract_information` aracında 'adres' alanı desteklenmemektedir. Desteklenen alanlar şunlardır: `dates`, `emails`, `hashtags`, `mentions`, `money`, `percentages`, `phones`, `proper_nouns`, `urls`. Metninizi tekrar analiz ettiğimde, "Kadıköy" ifadesi … | 16.1 sn |
