from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="YİĞİT AI Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    mode: str | None = None


def generate_local_reply(message: str, mode: str | None = None) -> tuple[str, str]:
    text = message.strip()
    lower = text.lower()
    active_mode = (mode or "standart").lower()

    if lower.startswith("/kisa "):
        active_mode = "kisa"
        text = text[6:].strip()
    elif lower.startswith("/qwen "):
        active_mode = "qwen"
        text = text[6:].strip()
    elif lower.startswith("/llama "):
        active_mode = "llama"
        text = text[7:].strip()

    if not text:
        return "Lütfen bir mesaj veya komut yaz.", active_mode

    if lower in ("/yardim", "/help", "yardım"):
        reply = (
            "YİĞİT AI komutları:\n"
            "- /kisa <mesaj>: Kısa ve öz yanıt verir.\n"
            "- /qwen <mesaj>: Analitik ve düzenli yanıt verir.\n"
            "- /llama <mesaj>: Detaylı ve açıklayıcı yanıt verir."
        )
        return reply, "yardim"

    if active_mode == "kisa":
        words = text.split()
        short_core = " ".join(words[:10])
        return f"Kısa yanıt ({short_core}): İsteğin alındı ve doğrudan işlendi.", "kisa"

    if active_mode == "qwen":
        return (
            f"[Qwen Modu] '{text}' konusu için adım adım özet:\n"
            "1. İstek doğrudan YİĞİT AI sunucusunda işlendi.\n"
            "2. Dış API anahtarı gerekmeden yanıt üretildi.\n"
            "3. İstersen /kisa veya /llama ile farklı ton seçebilirsin."
        ), "qwen"

    if active_mode == "llama":
        return (
            f"[Llama Modu] '{text}' hakkında kapsamlı yanıt:\n"
            "Bu sistem kendi sunucun üzerinde kesintisiz çalışacak şekilde yapılandırıldı. "
            "Harici bir API anahtarı girilmeden de komutları algılar, düzenli cevap döner ve "
            "ileride istersen dış model bağlantısı eklenecek alt yapıyı korur."
        ), "llama"

    return (
        f"YİĞİT AI yanıtı: '{text}' mesajını aldım. "
        "Sunucu dış API anahtarı olmadan kendi içinde aktif çalışıyor."
    ), "standart"


@app.get("/health")
def health():
    return {"status": "ok", "service": "YİĞİT AI Server", "external_api_required": False}


@app.post("/chat")
def chat(req: ChatRequest):
    reply, used_mode = generate_local_reply(req.message, req.mode)
    return {"reply": reply, "mode": used_mode}
