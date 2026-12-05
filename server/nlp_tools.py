"""Metin analiz araçlarının saf Python implementasyonları.

Bu modül MCP'den bağımsızdır: fonksiyonlar doğrudan test edilebilir ve
`text_analysis_server.py` tarafından MCP Tool olarak sunulur.

Tüm fonksiyonlar JSON'a çevrilebilir `dict` döndürür. Geçersiz girdilerde
`ValueError` fırlatılır; MCP sunucusu bunu `isError=true` sonucuna çevirir.
"""

from __future__ import annotations

import re
from collections import Counter

MAX_TEXT_LENGTH = 20_000

# ---------------------------------------------------------------------------
# Ortak yardımcılar
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[0-9a-zçğıöşüâîû]+(?:'[a-zçğıöşüâîû]+)?", re.IGNORECASE)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+|\n+")


def tr_lower(text: str) -> str:
    """Türkçe'ye uygun küçük harfe çevirme (I → ı, İ → i)."""
    return text.replace("I", "ı").replace("İ", "i").lower()


def validate_text(text: str) -> str:
    """Metni doğrular; boş veya çok uzun metinlerde ValueError fırlatır."""
    if not isinstance(text, str):
        raise ValueError("'text' parametresi metin (string) olmalıdır.")
    stripped = text.strip()
    if not stripped:
        raise ValueError("Analiz edilecek metin boş olamaz.")
    if len(stripped) > MAX_TEXT_LENGTH:
        raise ValueError(
            f"Metin çok uzun ({len(stripped)} karakter). "
            f"En fazla {MAX_TEXT_LENGTH} karakter desteklenir."
        )
    return stripped


def tokenize(text: str) -> list[str]:
    """Metni küçük harfli kelimelere ayırır. Kesme işaretli ekler atılır (Ankara'da → ankara)."""
    tokens = []
    for tok in _TOKEN_RE.findall(tr_lower(text)):
        tokens.append(tok.split("'")[0])
    return tokens


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s and s.strip()]


TR_STOPWORDS = {
    "ve", "ile", "bir", "bu", "şu", "o", "da", "de", "ki", "mi", "mı", "mu", "mü",
    "için", "gibi", "çok", "daha", "en", "ama", "fakat", "ancak", "veya", "ya", "hem",
    "ne", "her", "olarak", "olan", "oldu", "olduğu", "ise", "kadar", "sonra", "önce",
    "ben", "sen", "biz", "siz", "onlar", "bunu", "şunu", "onu", "bana", "sana", "ona",
    "değil", "var", "yok", "diye", "çünkü", "eğer", "hiç", "tüm", "bütün", "bazı",
    "şey", "nasıl", "neden", "niçin", "hangi", "kendi", "zaten", "artık", "hala", "hâlâ",
    "yani", "ise", "idi", "dır", "dir", "tır", "tir", "dur", "dür", "ın", "in", "nin",
    "nın", "den", "dan", "ten", "tan", "bile", "sadece", "yalnızca", "aynı", "üzere",
}
EN_STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "is", "are", "was", "were", "be", "been",
    "to", "of", "in", "on", "at", "for", "with", "by", "from", "as", "that", "this",
    "it", "its", "i", "you", "he", "she", "we", "they", "me", "my", "your", "our",
    "not", "no", "so", "very", "too", "do", "does", "did", "have", "has", "had",
    "will", "would", "can", "could", "there", "their", "what", "which", "who",
}
STOPWORDS = TR_STOPWORDS | EN_STOPWORDS


def detect_language(tokens: list[str], text: str) -> str:
    """Basit dil tahmini: Türkçe karakterler ve stopword oranına bakar."""
    tr_score = sum(1 for t in tokens if t in TR_STOPWORDS)
    en_score = sum(1 for t in tokens if t in EN_STOPWORDS)
    tr_score += 2 * len(re.findall(r"[çğışöüÇĞİŞÖÜ]", text)) / max(1, len(tokens))
    if tr_score == 0 and en_score == 0:
        return "bilinmiyor"
    return "tr" if tr_score >= en_score else "en"


# ---------------------------------------------------------------------------
# 1) Duygu analizi
# ---------------------------------------------------------------------------

# Türkçe kökler: kelimenin başı ile eşleşir (ek toleransı). En uzun eşleşme kazanır,
# böylece "sorunsuz" (olumlu) "sorun" (olumsuz) karşısında doğru yorumlanır.
TR_POSITIVE = {
    "güzel", "harika", "mükemmel", "muhteşem", "iyi", "başarı", "memnun", "beğen",
    "sev", "mutlu", "hızlı", "kaliteli", "tavsiye", "süper", "şahane", "keyif",
    "rahat", "kolay", "teşekkür", "temiz", "lezzet", "nazik", "olumlu", "fayda",
    "yararlı", "etkileyici", "sorunsuz", "kusursuz", "bayıl", "öneririm", "şık",
    "ilgiliydi", "sevin", "huzur", "uygun fiyat", "efsane", "kazan", "artış", "rekor",
    "eksiksiz",
}
TR_NEGATIVE = {
    "kötü", "berbat", "rezalet", "korkunç", "yavaş", "bozuk", "sorun", "problem",
    "şikayet", "şikâyet", "pişman", "memnuniyetsiz", "kırık", "pahalı", "kaba",
    "ilgisiz", "iade", "hata", "arıza", "çirkin", "üzgün", "üzücü", "sinir", "nefret",
    "rezil", "eksik", "zor", "olumsuz", "felaket", "maalesef", "gecikme", "gecikti",
    "kalitesiz", "sevimsiz", "hayal kırıklığı", "dolandır", "saçma", "vasat", "kayıp",
    "düşüş", "kriz", "zarar", "iptal", "tehlike", "endişe", "kaybet", "yorucu",
    "rahatsız", "zorla",
}
# Kök eşleşmesinin yanlış yakaladığı nötr kelimeler (ör. "sev" → "seviye")
NEUTRAL_EXCEPTIONS = ("seviye", "sevk", "hatay", "hatır", "zorunlu", "iyileştirme")
EN_POSITIVE = {
    "good", "great", "excellent", "amazing", "love", "loved", "like", "liked", "happy",
    "fast", "perfect", "recommend", "recommended", "best", "awesome", "nice",
    "wonderful", "fantastic", "satisfied", "clean", "friendly", "easy", "helpful",
}
EN_NEGATIVE = {
    "bad", "terrible", "awful", "horrible", "slow", "broken", "hate", "hated", "worst",
    "poor", "disappointed", "disappointing", "problem", "issue", "expensive", "rude",
    "dirty", "useless", "late", "bug", "buggy", "refund", "angry", "difficult",
}

TR_NEGATORS_AFTER = {
    "değil", "değildi", "değildir", "değilim", "yok", "yoktu", "etmem", "etmiyorum",
    "etmedim", "etmeyeceğim", "olmadı", "olmamış", "olmuyor",
}
EN_NEGATORS_BEFORE = {"not", "never", "no", "dont", "didnt", "isnt", "wasnt", "cant", "wont"}
INTENSIFIERS = {
    "çok", "aşırı", "gerçekten", "oldukça", "fazlasıyla", "son", "inanılmaz",
    "very", "really", "extremely", "so", "super", "totally",
}
# Türkçe fiil olumsuzluk ekleri: "beğenmedim", "sevmiyorum", "önermem" ...
_TR_VERB_NEG_SUFFIX = ("med", "mad", "miyor", "mıyor", "mez", "maz", "mem", "mam",
                       "meyece", "mayaca", "memiş", "mamış")
_TR_VERB_STEMS = {"beğen", "sev", "bayıl", "kazan", "memnun", "öner"}


def _match_lexicon(token: str, lexicon: set[str]) -> str | None:
    """Kök eşleşmesi: token, sözlükteki bir kökle başlıyorsa en uzun kökü döndürür."""
    if token.startswith(NEUTRAL_EXCEPTIONS):
        return None
    best = None
    for stem in lexicon:
        if " " in stem:
            continue
        if token.startswith(stem) and (best is None or len(stem) > len(best)):
            best = stem
    return best


def _sentence_sentiment(sentence: str) -> dict:
    tokens = [t.replace("'", "") for t in _TOKEN_RE.findall(tr_lower(sentence))]
    lowered = tr_lower(sentence)
    pos_score = 0.0
    neg_score = 0.0
    matches: list[dict] = []

    # Çok kelimeli ifadeler
    for phrase_set, polarity in ((TR_POSITIVE, 1), (TR_NEGATIVE, -1)):
        for phrase in phrase_set:
            if " " in phrase and phrase in lowered:
                if polarity > 0:
                    pos_score += 1
                else:
                    neg_score += 1
                matches.append({"word": phrase, "polarity": "olumlu" if polarity > 0 else "olumsuz",
                                "weight": 1.0, "negated": False})

    for i, tok in enumerate(tokens):
        polarity = 0
        stem = None
        if tok in EN_POSITIVE:
            polarity, stem = 1, tok
        elif tok in EN_NEGATIVE:
            polarity, stem = -1, tok
        else:
            p = _match_lexicon(tok, TR_POSITIVE)
            n = _match_lexicon(tok, TR_NEGATIVE)
            if p and (not n or len(p) >= len(n)):
                polarity, stem = 1, p
            elif n:
                polarity, stem = -1, n
        if not polarity:
            continue

        weight = 1.0
        prev_tok = tokens[i - 1] if i > 0 else ""
        next_tok = tokens[i + 1] if i + 1 < len(tokens) else ""
        if prev_tok in INTENSIFIERS:
            weight = 1.5

        negated = False
        if next_tok in TR_NEGATORS_AFTER or prev_tok in EN_NEGATORS_BEFORE or prev_tok.endswith("nt"):
            negated = True
        if stem in _TR_VERB_STEMS and tok[len(stem):].startswith(_TR_VERB_NEG_SUFFIX):
            negated = True
        if negated:
            polarity = -polarity
            weight *= 0.8  # "iyi değil" ≈ kötü ama daha zayıf

        if polarity > 0:
            pos_score += weight
        else:
            neg_score += weight
        matches.append({
            "word": tok,
            "polarity": "olumlu" if polarity > 0 else "olumsuz",
            "weight": round(weight, 2),
            "negated": negated,
        })

    total = pos_score + neg_score
    score = 0.0 if total == 0 else (pos_score - neg_score) / total
    if total == 0:
        label = "nötr"
    elif score > 0.2:
        label = "olumlu"
    elif score < -0.2:
        label = "olumsuz"
    else:
        label = "karışık"
    return {
        "label": label,
        "score": round(score, 3),
        "positive_weight": round(pos_score, 2),
        "negative_weight": round(neg_score, 2),
        "matches": matches,
    }


def analyze_sentiment(text: str) -> dict:
    """Metnin duygu durumunu (olumlu / olumsuz / nötr / karışık) belirler."""
    text = validate_text(text)
    overall = _sentence_sentiment(text)
    sentences = split_sentences(text)
    n_matches = len(overall["matches"])
    confidence = "düşük" if n_matches == 0 else ("orta" if n_matches < 3 else "yüksek")
    result = {
        "label": overall["label"],
        "score": overall["score"],
        "confidence": confidence,
        "positive_weight": overall["positive_weight"],
        "negative_weight": overall["negative_weight"],
        "sentiment_words": overall["matches"],
        "sentence_count": len(sentences),
    }
    if len(sentences) > 1:
        result["sentences"] = [
            {"index": i, "text": s, "label": r["label"], "score": r["score"]}
            for i, s in enumerate(sentences)
            for r in [_sentence_sentiment(s)]
        ]
    return result


# ---------------------------------------------------------------------------
# 2) Konu sınıflandırma
# ---------------------------------------------------------------------------

CATEGORY_KEYWORDS: dict[str, set[str]] = {
    "spor": {
        "maç", "gol", "futbol", "basketbol", "voleybol", "takım", "lig", "şampiyon",
        "transfer", "teknik direktör", "hakem", "stadyum", "oyuncu", "turnuva", "olimpiyat",
        "sezon", "kupa", "antrenman", "taraftar", "skor", "derbi", "galibiyet", "mağlubiyet",
        "football", "match", "goal", "team", "league", "player",
    },
    "ekonomi": {
        "ekonomi", "enflasyon", "faiz", "borsa", "dolar", "euro", "kur", "merkez bankası",
        "piyasa", "yatırım", "ihracat", "ithalat", "büyüme", "bütçe", "vergi", "fiyat",
        "zam", "maaş", "şirket", "hisse", "kredi", "banka", "gelir", "gider", "kâr", "kar",
        "zarar", "ticaret", "satış", "milyar", "milyon", "veriler", "economy", "inflation", "market",
        "stock", "price", "investment",
    },
    "teknoloji": {
        "teknoloji", "yazılım", "donanım", "yapay zeka", "yapay zekâ", "bilgisayar",
        "telefon", "internet", "uygulama", "robot", "algoritma", "veri", "siber", "bulut",
        "işlemci", "çip", "kod", "programlama", "dijital", "elektronik", "model", "ai",
        "software", "computer", "app", "data", "cloud", "technology", "smartphone",
        "güncelleme", "batarya", "şarj", "ekran",
    },
    "sağlık": {
        "sağlık", "hastane", "doktor", "hasta", "tedavi", "ilaç", "aşı", "virüs", "salgın",
        "hastalık", "ameliyat", "tıp", "tıbbi", "kanser", "diyabet", "beslenme", "egzersiz",
        "hemşire", "klinik", "teşhis", "semptom", "bağışıklık", "health", "hospital",
        "doctor", "patient", "vaccine", "disease", "treatment",
    },
    "siyaset": {
        "seçim", "parti", "milletvekili", "meclis", "bakan", "cumhurbaşkanı", "hükümet",
        "muhalefet", "oy", "anayasa", "yasa", "kanun", "belediye", "başkan", "siyasi",
        "politika", "diplomasi", "büyükelçi", "election", "government", "minister",
        "parliament", "vote", "policy",
    },
    "eğitim": {
        "okul", "öğrenci", "öğretmen", "üniversite", "sınav", "ders", "eğitim", "müfredat",
        "lise", "akademik", "burs", "mezun", "kampüs", "ödev", "not ortalaması", "yks",
        "lgs", "öğretim", "school", "student", "teacher", "university", "exam", "course",
    },
    "kültür-sanat": {
        "film", "sinema", "müzik", "konser", "tiyatro", "sergi", "roman", "kitap", "yazar",
        "şarkı", "albüm", "sanatçı", "festival", "resim", "müze", "oyuncu", "dizi",
        "yönetmen", "şiir", "edebiyat", "movie", "music", "concert", "book", "art",
    },
}
VALID_CATEGORIES = sorted(CATEGORY_KEYWORDS)
# Kök eşleşmesinde yanlış pozitif üreten kısa kelimeler yalnızca tam eşleşir
# (ör. "zam" → "zaman", "aşı" → "aşırı", "oy" → "oyuncu").
EXACT_ONLY_KEYWORDS = {"kur", "oy", "ai", "app", "zam", "aşı", "kar", "veri", "kod", "gol", "dizi", "not"}


def classify_text(text: str, categories: list[str] | None = None) -> dict:
    """Metni konu kategorilerine göre sınıflandırır."""
    text = validate_text(text)
    if categories:
        normalized = [tr_lower(c.strip()) for c in categories]
        invalid = [c for c in normalized if c not in CATEGORY_KEYWORDS]
        if invalid:
            raise ValueError(
                f"Geçersiz kategori(ler): {', '.join(invalid)}. "
                f"Geçerli kategoriler: {', '.join(VALID_CATEGORIES)}"
            )
        candidates = list(dict.fromkeys(normalized))
    else:
        candidates = VALID_CATEGORIES

    lowered = tr_lower(text)
    tokens = tokenize(text)
    scores: dict[str, float] = {}
    evidence: dict[str, list[str]] = {}
    for cat in candidates:
        hits: list[str] = []
        for kw in CATEGORY_KEYWORDS[cat]:
            if " " in kw:
                if kw in lowered:
                    hits.append(kw)
            else:
                # Kısa anahtar kelimelerde tam eşleşme, uzunlarda kök (ek toleransı)
                for tok in tokens:
                    if tok == kw or (kw not in EXACT_ONLY_KEYWORDS and len(kw) >= 3
                                     and tok.startswith(kw)):
                        hits.append(tok)
        scores[cat] = float(len(hits))
        evidence[cat] = sorted(set(hits))

    total = sum(scores.values())
    if total == 0:
        return {
            "top_category": "belirsiz",
            "confidence": 0.0,
            "scores": {c: 0.0 for c in candidates},
            "evidence": {},
            "note": "Metinde bilinen kategorilere ait anahtar kelime bulunamadı.",
        }

    probs = {c: round(s / total, 3) for c, s in sorted(scores.items(), key=lambda kv: -kv[1])}
    top = next(iter(probs))
    return {
        "top_category": top,
        "confidence": probs[top],
        "scores": probs,
        "evidence": {c: evidence[c] for c in probs if evidence[c]},
    }


# ---------------------------------------------------------------------------
# 3) Bilgi çıkarımı
# ---------------------------------------------------------------------------

_MONTHS = (
    "ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık|"
    "january|february|march|april|may|june|july|august|september|october|november|december"
)
_PATTERNS: dict[str, re.Pattern] = {
    "emails": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    "urls": re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE),
    "phones": re.compile(
        r"(?<![\w.])(?:\+90[\s-]?|0)?\(?[2-5]\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)"
    ),
    "dates": re.compile(
        r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b"
        r"|\b\d{4}-\d{2}-\d{2}\b"
        rf"|\b\d{{1,2}}\s+(?:{_MONTHS})(?:\s+\d{{4}})?\b"
        rf"|\b(?:{_MONTHS})\s+\d{{4}}\b",
        re.IGNORECASE,
    ),
    "money": re.compile(
        r"(?:[$€₺£]\s?\d[\d.,]*(?:\s?(?:milyon|milyar|bin))?)"
        r"|(?:\d[\d.,]*\s?(?:milyon|milyar|bin)?\s?(?:tl|₺|lira|dolar|euro|avro|usd|eur|\$|€|£)(?![\w]))",
        re.IGNORECASE,
    ),
    "percentages": re.compile(r"%\s?\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s?%|yüzde\s+\d+(?:[.,]\d+)?",
                              re.IGNORECASE),
    "hashtags": re.compile(r"(?<!\w)#\w+"),
    "mentions": re.compile(r"(?<![\w.])@\w+(?!\.\w)"),
}
VALID_FIELDS = sorted(list(_PATTERNS) + ["proper_nouns"])

_MONTH_SET = set(_MONTHS.split("|"))
_CAP_WORD_RE = re.compile(r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:'[a-zçğıöşü]+)?")


def _extract_proper_nouns(text: str) -> list[str]:
    """Cümle başı olmayan büyük harfli kelime gruplarını özel isim adayı olarak döndürür."""
    found: list[str] = []
    for sentence in split_sentences(text):
        words = sentence.split()
        current: list[str] = []
        for i, raw in enumerate(words):
            word = raw.strip(".,;:!?()\"“”")
            m = _CAP_WORD_RE.fullmatch(word)
            base = tr_lower(word.split("'")[0])
            is_candidate = (bool(m) and (i > 0 or "'" in word)
                            and base not in STOPWORDS and base not in _MONTH_SET)
            if is_candidate:
                current.append(word.split("'")[0])
            else:
                if current:
                    found.append(" ".join(current))
                current = []
            # Noktalama öbeği sonlandırır
            if current and raw != word:
                found.append(" ".join(current))
                current = []
        if current:
            found.append(" ".join(current))
    return list(dict.fromkeys(found))


def extract_information(text: str, fields: list[str] | None = None) -> dict:
    """Metinden yapılandırılmış bilgi (e-posta, telefon, tarih, tutar ...) çıkarır."""
    text = validate_text(text)
    if fields:
        requested = [f.strip().lower() for f in fields]
        invalid = [f for f in requested if f not in VALID_FIELDS]
        if invalid:
            raise ValueError(
                f"Geçersiz alan(lar): {', '.join(invalid)}. "
                f"Geçerli alanlar: {', '.join(VALID_FIELDS)}"
            )
        requested = list(dict.fromkeys(requested))
    else:
        requested = VALID_FIELDS

    results: dict[str, list[str]] = {}
    for field in requested:
        if field == "proper_nouns":
            values = _extract_proper_nouns(text)
        else:
            values = [m.group(0).strip().rstrip(".,;:)") for m in _PATTERNS[field].finditer(text)]
            values = list(dict.fromkeys(v for v in values if v))
        results[field] = values

    # E-posta içindeki parçaların URL/mention olarak tekrar sayılmasını engelle
    if "emails" in results and "mentions" in results:
        results["mentions"] = [m for m in results["mentions"]
                               if not any(m in e for e in results["emails"])]

    counts = {k: len(v) for k, v in results.items()}
    return {
        "extracted": results,
        "counts": counts,
        "total_found": sum(counts.values()),
    }


# ---------------------------------------------------------------------------
# 4) Metin istatistikleri
# ---------------------------------------------------------------------------

def text_statistics(text: str, top_n: int = 10) -> dict:
    """Metnin istatistiklerini ve en sık geçen anahtar kelimeleri hesaplar."""
    text = validate_text(text)
    if not isinstance(top_n, int) or not 1 <= top_n <= 50:
        raise ValueError("'top_n' 1 ile 50 arasında bir tam sayı olmalıdır.")

    tokens = tokenize(text)
    words = [t for t in tokens if not t.isdigit()]
    sentences = split_sentences(text)
    content_words = [w for w in words if w not in STOPWORDS and len(w) > 2]
    freq = Counter(content_words)

    word_count = len(words)
    return {
        "language": detect_language(tokens, text),
        "character_count": len(text),
        "character_count_no_spaces": len(re.sub(r"\s", "", text)),
        "word_count": word_count,
        "unique_word_count": len(set(words)),
        "sentence_count": len(sentences),
        "avg_word_length": round(sum(map(len, words)) / word_count, 2) if word_count else 0.0,
        "avg_sentence_length_words": round(word_count / len(sentences), 2) if sentences else 0.0,
        "lexical_diversity": round(len(set(words)) / word_count, 3) if word_count else 0.0,
        "top_keywords": [{"word": w, "count": c} for w, c in freq.most_common(top_n)],
    }
