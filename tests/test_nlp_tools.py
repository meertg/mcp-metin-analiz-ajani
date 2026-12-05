"""NLP araç fonksiyonlarının birim testleri (MCP'siz, doğrudan çağrı)."""

import pytest

from server import nlp_tools as nt


# --- Ortak doğrulama -------------------------------------------------------

@pytest.mark.parametrize("fn", [nt.analyze_sentiment, nt.classify_text,
                                nt.extract_information, nt.text_statistics])
@pytest.mark.parametrize("bad", ["", "   ", "\n\t"])
def test_empty_text_rejected(fn, bad):
    with pytest.raises(ValueError, match="boş"):
        fn(bad)


def test_too_long_text_rejected():
    with pytest.raises(ValueError, match="çok uzun"):
        nt.analyze_sentiment("a " * nt.MAX_TEXT_LENGTH)


def test_turkish_lower():
    assert nt.tr_lower("IŞIK İSTANBUL") == "ışık istanbul"


# --- Duygu analizi ---------------------------------------------------------

@pytest.mark.parametrize("text,label", [
    ("Ürün harika, kargo çok hızlıydı. Teşekkürler!", "olumlu"),
    ("Sorunsuz bir alışverişti.", "olumlu"),
    ("Berbat bir deneyimdi, ürün bozuk geldi.", "olumsuz"),
    ("Hiç beğenmedim, tavsiye etmem.", "olumsuz"),
    ("Kalitesi iyi değil.", "olumsuz"),
    ("The service was not good and very slow.", "olumsuz"),
    ("Great product, I love it!", "olumlu"),
    ("Toplantı saat üçte başlayacak.", "nötr"),
    ("Seviye tespit sınavı yarın.", "nötr"),
])
def test_sentiment_labels(text, label):
    assert nt.analyze_sentiment(text)["label"] == label


def test_sentiment_negation_flag():
    words = nt.analyze_sentiment("Hiç memnun değilim.")["sentiment_words"]
    assert words and words[0]["negated"] is True and words[0]["polarity"] == "olumsuz"


def test_sentiment_sentence_breakdown():
    r = nt.analyze_sentiment("Yemekler çok lezzetliydi. Garson ise kabaydı.")
    labels = [s["label"] for s in r["sentences"]]
    assert labels == ["olumlu", "olumsuz"]
    assert -1 <= r["score"] <= 1


# --- Konu sınıflandırma ----------------------------------------------------

@pytest.mark.parametrize("text,cat", [
    ("Takım dün akşamki derbide iki gol attı ve ligde liderliğe yükseldi.", "spor"),
    ("Merkez Bankası faiz oranını sabit tuttu, dolar kuru ve borsa yükseldi.", "ekonomi"),
    ("Yeni yapay zeka modeli yazılım geliştiricilere kod yazmada yardım ediyor.", "teknoloji"),
    ("Hastanede doktorlar yeni tedavi yöntemini hastalar üzerinde denedi.", "sağlık"),
    ("Seçim öncesi partiler meclis gündemini yoğun tartıştı.", "siyaset"),
    ("Üniversite sınavına girecek öğrenciler için yeni müfredat açıklandı.", "eğitim"),
    ("Yönetmenin yeni filmi festivalde büyük ilgi gördü.", "kültür-sanat"),
])
def test_classification(text, cat):
    assert nt.classify_text(text)["top_category"] == cat


def test_classification_unknown():
    r = nt.classify_text("Bugün hava güzel.")
    assert r["top_category"] == "belirsiz"


def test_classification_no_false_prefix_matches():
    # "zaman" → "zam", "aşırı" → "aşı" gibi yanlış eşleşmeler olmamalı
    assert nt.classify_text("Zaman aşırı hızlı geçti.")["top_category"] == "belirsiz"


def test_classification_subset_and_invalid():
    r = nt.classify_text("Maçta gol yağmuru vardı.", categories=["Spor", "ekonomi"])
    assert set(r["scores"]) == {"spor", "ekonomi"}
    with pytest.raises(ValueError, match="Geçersiz kategori"):
        nt.classify_text("Maç", categories=["magazin"])


# --- Bilgi çıkarımı --------------------------------------------------------

SAMPLE = (
    "Toplantı 15 Mart 2025 tarihinde İstanbul'da yapılacak. Bilgi için ali.veli@ornek.com "
    "veya 0532 123 45 67 numarasını arayın. Bütçe 2.500.000 TL, artış %12. "
    "Detay: https://ornek.com/duyuru. #toplanti @ahmet ile Ahmet Yılmaz katılacak. "
    "Son tarih 01.04.2025, ücret $300."
)


def test_extract_all_fields():
    ex = nt.extract_information(SAMPLE)["extracted"]
    assert ex["emails"] == ["ali.veli@ornek.com"]
    assert ex["phones"] == ["0532 123 45 67"]
    assert ex["urls"] == ["https://ornek.com/duyuru"]
    assert "15 Mart 2025" in ex["dates"] and "01.04.2025" in ex["dates"]
    assert "2.500.000 TL" in ex["money"] and "$300" in ex["money"]
    assert ex["percentages"] == ["%12"]
    assert ex["hashtags"] == ["#toplanti"]
    assert ex["mentions"] == ["@ahmet"]
    assert "İstanbul" in ex["proper_nouns"] and "Ahmet Yılmaz" in ex["proper_nouns"]
    assert "Mart" not in ex["proper_nouns"]


def test_extract_selected_fields():
    r = nt.extract_information(SAMPLE, fields=["emails", "money"])
    assert set(r["extracted"]) == {"emails", "money"}
    assert r["total_found"] == 3


def test_extract_invalid_field():
    with pytest.raises(ValueError, match="Geçersiz alan"):
        nt.extract_information(SAMPLE, fields=["adres"])


def test_extract_nothing_found():
    assert nt.extract_information("merhaba dünya", fields=["emails"])["total_found"] == 0


# --- İstatistikler ---------------------------------------------------------

def test_statistics():
    r = nt.text_statistics("Yapay zeka gelişiyor. Yapay zeka modelleri kod yazıyor.", top_n=2)
    assert r["language"] == "tr"
    assert r["word_count"] == 8
    assert r["sentence_count"] == 2
    assert r["top_keywords"] == [{"word": "yapay", "count": 2}, {"word": "zeka", "count": 2}]


def test_statistics_english():
    assert nt.text_statistics("This is a simple test of the system.")["language"] == "en"


@pytest.mark.parametrize("bad", [0, 51, -3])
def test_statistics_invalid_top_n(bad):
    with pytest.raises(ValueError, match="top_n"):
        nt.text_statistics("Merhaba dünya", top_n=bad)
