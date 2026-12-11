"""Metin Analiz Ajanı: LLM (Ollama veya Gemini) + MCP araçları ile ReAct tarzı agent döngüsü.

Akış (her kullanıcı isteği için):
    1. Kullanıcı mesajı geçmişe eklenir.
    2. LLM'e geçmiş + MCP'den keşfedilen araç şemaları gönderilir.
    3. LLM araç isterse → araç MCP `call_tool` ile çağrılır → sonuç (veya hata)
       LLM'e geri verilir → 2. adıma dönülür.
    4. LLM araç istemezse cevabı nihai cevaptır (görev tamam).
    5. MAX_STEPS adımda bitmezse döngü durdurulur.

Araçlar hiçbir zaman doğrudan import edilmez; yalnızca MCP protokolü üzerinden çağrılır.
Sağlayıcı .env'deki LLM_PROVIDER ile seçilir (ollama | gemini).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import ollama
from google import genai
from google.genai import errors, types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
MAX_STEPS = 8                # bir istekte en fazla kaç LLM çağrısı yapılabilir
RETRY_WAITS = [5, 10]        # geçici hatalarda tekrar denemeden önce beklenecek saniyeler
RETRY_CODES = {429, 503}     # 429: rate limit, 503: model aşırı yoğun / meşgul
TIMEOUTS = {"gemini": 60, "ollama": 180}  # cevapsız kalan istek kaç sn sonra kesilir
HISTORY_TURNS = 3            # geçmişte tutulacak kullanıcı isteği sayısı (yenisi dahil)
CUT_WARNING = ("[Uyarı: cevap, modelin context sınırı dolduğu için kesildi. 'yeni' yazarak geçmişi "
               "sıfırlayın veya .env'de OLLAMA_NUM_CTX'i artırın.]")

SYSTEM_PROMPT = """Sen Türkçe ağırlıklı bir metin analiz asistanısın.
Elindeki araçlar: duygu analizi, konu sınıflandırma, bilgi çıkarımı ve metin istatistikleri.
- Metin üzerinde analiz gereken isteklerde mutlaka uygun aracı kullan; sonucu tahmin etme.
- Nihai cevaptaki her analiz bilgisi (duygu, konu, e-posta, tarih, tutar vb.) bir araç çıktısından
  gelmeli. Bir bilgiyi henüz araçla almadıysan, cevap vermeden önce ilgili aracı çağır.
  E-posta, tarih, tutar gibi bilgileri metinden kendin okuma; extract_information ile çıkar.
- classify_text'i categories parametresi olmadan çağır; kategoriyi sen tahmin edip parametreye
  yazma. categories'i yalnızca kullanıcı açıkça belirli kategoriler arasından seçim isterse ver.
- Gerekirse birden fazla aracı sırayla kullan ve bir aracın sonucuna göre sonraki adıma karar ver.
- Genel bilgi sorularında (ör. "MCP nedir?") araç kullanmadan doğrudan cevap ver.
- Bir araç hata dönerse hata mesajını oku. Hata mesajı geçerli değerleri listeliyorsa, kullanıcıya
  cevap vermeden önce aracı o listedeki, isteğe en uygun değer(ler)le mutlaka tekrar çağır.
  Sonra hatanın nedenini ve yeni çağrının sonucunu açıkla.
- Nihai cevabı kısa ve Türkçe ver."""

SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "server.text_analysis_server"],
    cwd=str(ROOT),
)


# ---------------------------------------------------------------- MCP tarafı

@asynccontextmanager
async def connect_mcp():
    """MCP server'ı alt süreç olarak başlatır ve oturum açar."""
    async with stdio_client(SERVER) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


async def discover_tools(session: ClientSession) -> list:
    """MCP list_tools ile sunucudaki araçları keşfeder."""
    return (await session.list_tools()).tools


def fix_list_args(schema: dict, args: dict) -> dict:
    """Küçük modeller (ör. Qwen) liste parametrelerini bazen string gönderir:
    "emails" veya '["emails"]'. Şemada array olan parametreleri listeye çevirir."""
    fixed = dict(args)
    for key, value in args.items():
        prop = schema.get("properties", {}).get(key, {})
        is_array = prop.get("type") == "array" or any(o.get("type") == "array" for o in prop.get("anyOf", []))
        if is_array and isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                pass
            fixed[key] = value if isinstance(value, list) else [v.strip() for v in value.split(",")]
    return fixed


async def call_mcp_tool(session: ClientSession, name: str, args: dict) -> tuple[object, bool]:
    """Aracı MCP call_tool ile çağırır. (sonuç, is_error) döner."""
    try:
        result = await session.call_tool(name, args)
    except Exception as e:  # MCP bağlantı / protokol hatası
        return f"MCP çağrısı başarısız: {e}", True
    if result.structured_content is not None and not result.is_error:
        return result.structured_content, False
    text = "\n".join(getattr(c, "text", str(c)) for c in result.content)
    return text, result.is_error


# ---------------------------------------------------------------- LLM tarafı

def make_llm() -> dict:
    """Sağlayıcı, istemci ve modeller (ana + yedek) .env'den okunur."""
    provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    if provider == "ollama":
        client = ollama.AsyncClient(host=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
        models = [os.getenv("OLLAMA_MODEL", "qwen3.5:9b-q4_K_M"), os.getenv("OLLAMA_FALLBACK_MODEL")]
        # Ollama varsayılan context'i (4096 token) birkaç istekten sonra doluyor:
        num_ctx = int(os.getenv("OLLAMA_NUM_CTX", "16384"))
    elif provider == "gemini":
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY bulunamadı. .env.example dosyasını .env olarak kopyalayıp anahtarı yazın.")
        client = genai.Client(api_key=api_key)
        models = [os.getenv("GEMINI_MODEL", "gemini-3.8-flash"), os.getenv("GEMINI_FALLBACK_MODEL")]
        num_ctx = None  # Gemini'nin context penceresi çok geniş, ayar gerekmez
    else:
        raise RuntimeError(f"Geçersiz LLM_PROVIDER: {provider} (ollama veya gemini olmalı)")
    return {"provider": provider, "client": client, "models": [m for m in models if m], "num_ctx": num_ctx}


def simplify_schema(schema: dict) -> dict:
    """İsteğe bağlı parametrelerdeki anyOf: [X, null] yapısını X'e indirger.
    Küçük yerel modeller anyOf'u anlamakta zorlanıp listeleri string olarak gönderiyor."""
    props = {}
    for key, prop in schema.get("properties", {}).items():
        options = [o for o in prop.get("anyOf", []) if o.get("type") != "null"]
        if len(options) == 1:
            prop = {**{k: v for k, v in prop.items() if k != "anyOf"}, **options[0]}
        props[key] = prop
    return {**schema, "properties": props}


def llm_tools(provider: str, mcp_tools: list):
    """MCP araç şemalarını sağlayıcının beklediği tool formatına çevirir."""
    if provider == "ollama":
        return [{"type": "function", "function": {
            "name": t.name, "description": t.description, "parameters": simplify_schema(t.input_schema)}}
            for t in mcp_tools]
    return [types.Tool(function_declarations=[types.FunctionDeclaration(
        name=t.name, description=t.description, parameters_json_schema=t.input_schema) for t in mcp_tools])]


def user_message(provider: str, text: str):
    if provider == "ollama":
        return {"role": "user", "content": text}
    return types.Content(role="user", parts=[types.Part(text=text)])


def tool_result_messages(provider: str, results: list) -> list:
    """Araç sonuçlarını LLM'e geri verilecek mesaj(lar)a çevirir. results: (çağrı, payload) listesi."""
    if provider == "ollama":
        return [{"role": "tool", "tool_name": call["name"], "content": json.dumps(payload, ensure_ascii=False)}
                for call, payload in results]
    parts = [types.Part(function_response=types.FunctionResponse(id=call["id"], name=call["name"], response=payload))
             for call, payload in results]
    return [types.Content(role="user", parts=parts)]


async def call_model(llm: dict, model: str, history: list, tools) -> tuple[object, str, list]:
    """Tek bir LLM çağrısı. (geçmişe eklenecek asistan mesajı, metin, araç çağrıları) döner."""
    client = llm["client"]
    if llm["provider"] == "ollama":
        response = await client.chat(
            model=model,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}] + history,
            tools=tools,
            think=False,  # Qwen'in düşünme modu kapalı: her adım çok daha hızlı
            options={
                "temperature": 0,             # aynı istekte aynı karar (demo tekrarlanabilir olsun)
                "num_ctx": llm["num_ctx"],    # context penceresi (token)
            },
        )
        msg = response.message
        calls = [{"id": None, "name": tc.function.name, "args": dict(tc.function.arguments or {})}
                 for tc in (msg.tool_calls or [])]
        text = msg.content or ""
        if response.done_reason == "length":  # context doldu, cevap yarıda kesildi
            print(f"   {CUT_WARNING}")
            text += f"\n\n{CUT_WARNING}"
        return msg, text, calls

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=tools,
        # Araçları SDK değil, bizim döngümüz (MCP üzerinden) çağıracak:
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    response = await client.aio.models.generate_content(model=model, contents=history, config=config)
    content = response.candidates[0].content if response.candidates else None
    if content is None:
        raise RuntimeError("LLM boş cevap döndü.")
    calls = [{"id": fc.id, "name": fc.name, "args": dict(fc.args or {})} for fc in (response.function_calls or [])]
    return content, "" if calls else (response.text or ""), calls


def retry_reason(e: Exception, timeout: int) -> str | None:
    """Hata geçiciyse (429/503/zaman aşımı) kısa açıklamasını, değilse None döner."""
    if isinstance(e, asyncio.TimeoutError):
        return f"{timeout} sn zaman aşımı"
    if isinstance(e, errors.APIError) and e.code in RETRY_CODES:
        return f"{e.code} {e.status}"
    if isinstance(e, ollama.ResponseError) and e.status_code in RETRY_CODES:
        return f"{e.status_code} {e.error}"
    return None


async def ask_llm(llm: dict, history: list, tools):
    """LLM'i çağırır. Geçici hatada bekleyip tekrar dener; yine olmazsa sonraki (yedek)
    modele geçer. Başarılı modeli listenin başına alır, böylece sonraki çağrılar
    doğrudan çalışan modelle yapılır."""
    models, timeout = llm["models"], TIMEOUTS[llm["provider"]]
    for i, model in enumerate(models):
        if i > 0:
            print(f"   (yedek modele geçiliyor: {model})")
        for wait in RETRY_WAITS + [None]:
            try:
                result = await asyncio.wait_for(call_model(llm, model, history, tools), timeout=timeout)
                models.remove(model)
                models.insert(0, model)
                return result
            except Exception as e:
                reason = retry_reason(e, timeout)
                if reason is None:  # kalıcı hata (ör. geçersiz anahtar, Ollama kapalı)
                    raise
                if wait is None:  # bu modelin denemeleri bitti
                    if i == len(models) - 1:
                        raise RuntimeError(f"Tüm modeller başarısız oldu ({reason})") from e
                    break
                print(f"   ({model}: {reason} – {wait} sn bekleniyor...)")
                await asyncio.sleep(wait)


# ---------------------------------------------------------------- Agent döngüsü

def short(value: object, limit: int = 300) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + " ..."


def is_user_request(msg) -> bool:
    """Mesaj kullanıcının yazdığı bir istek mi? (Gemini'de araç sonuçları da role=user olur.)"""
    if isinstance(msg, dict):
        return msg.get("role") == "user"
    return msg.role == "user" and bool(msg.parts) and msg.parts[0].text is not None


def trim_history(history: list) -> None:
    """Geçmişte yalnızca son HISTORY_TURNS - 1 isteği (ve onlara ait araç mesajlarını) bırakır.
    Kesim her zaman bir kullanıcı isteğinin başından yapılır; böylece bir araç çağrısı
    sonucundan ayrılmaz."""
    starts = [i for i, msg in enumerate(history) if is_user_request(msg)]
    if len(starts) >= HISTORY_TURNS:
        del history[:starts[-(HISTORY_TURNS - 1)]]


async def run_agent(session, llm: dict, mcp_tools: list, history: list, user_input: str) -> dict:
    """Bir kullanıcı isteğini agent döngüsüyle işler.

    State:
        history    – konuşma geçmişi (istekler arasında korunur, son HISTORY_TURNS istekle sınırlı)
        tool_calls – bu istekte çağrılan araçlar: araç, argüman, sonuç, is_error
        step       – adım sayacı (LLM çağrısı sayısı)
    """
    provider = llm["provider"]
    tools = llm_tools(provider, mcp_tools)
    schemas = {t.name: t.input_schema for t in mcp_tools}
    trim_history(history)
    history.append(user_message(provider, user_input))
    tool_calls = []

    for step in range(1, MAX_STEPS + 1):
        try:
            assistant_msg, text, calls = await ask_llm(llm, history, tools)
        except Exception as e:  # API anahtarı, ağ, kota, Ollama kapalı vb.
            return {"answer": f"LLM hatası: {e}", "tool_calls": tool_calls, "steps": step, "ok": False}
        history.append(assistant_msg)

        if not calls:  # araç istenmedi → nihai cevap, görev tamam
            if not text.strip():
                return {"answer": f"[Uyarı: model boş cevap döndü.] {CUT_WARNING}",
                        "tool_calls": tool_calls, "steps": step, "ok": False}
            return {"answer": text, "tool_calls": tool_calls, "steps": step, "ok": CUT_WARNING not in text}

        # LLM'in istediği her aracı MCP üzerinden çağır, sonuçları geri ver
        results = []
        for call in calls:
            call["args"] = fix_list_args(schemas.get(call["name"], {}), call["args"])
            print(f"[adım {step}] → {call['name']}({json.dumps(call['args'], ensure_ascii=False)})")
            result, is_error = await call_mcp_tool(session, call["name"], call["args"])
            print(f"[adım {step}] ← {'HATA: ' if is_error else ''}{short(result)}")

            tool_calls.append({"tool": call["name"], "args": call["args"], "result": result, "is_error": is_error})
            results.append((call, {"error": result} if is_error else {"result": result}))
        history.extend(tool_result_messages(provider, results))

    return {"answer": f"Maksimum adım sınırına ({MAX_STEPS}) ulaşıldı, görev tamamlanamadı.",
            "tool_calls": tool_calls, "steps": MAX_STEPS, "ok": False}
