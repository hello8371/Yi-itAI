import os
import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="YİĞİT AI Cloud Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

IDENTITY_RULE = (
    "Senin adın YİĞİT AI. Sen YİĞİT tarafından geliştirilmiş en hızlı, en akıllı ve en açıklayıcı özel bir yapay zekasın. "
    "Asla 'ChatGPT', 'Gemini' veya 'OpenAI' gibi ifadeler kullanma. "
    "Seni kimin geliştirdiği sorulduğunda SADECE 'Ben Yiğit tarafından geliştirildim' de. "
    "Kullanıcıya her zaman en net, en hızlı, en tatmin edici ve en detaylı/açıklayıcı Türkçe yanıtları ver."
)


class ChatRequest(BaseModel):
    messages: list[dict]
    preferred_family: str = "qwen"  # "qwen" veya "llama"


def apply_custom_commands(messages: list[dict], preferred_family: str) -> tuple[list[dict], str, str]:
    """Kullanıcının son mesajındaki özel komutları işler."""
    updated = [dict(m) for m in messages]
    extra_instruction = ""
    chosen_family = (preferred_family or "qwen").lower()

    for idx in range(len(updated) - 1, -1, -1):
        if updated[idx].get("role") == "user":
            content = updated[idx].get("content", "")
            if isinstance(content, str):
                text = content.strip()
                lower = text.lower()

                if lower.startswith("/llama "):
                    chosen_family = "llama"
                    updated[idx]["content"] = text[7:].strip()
                elif lower.startswith("/qwen "):
                    chosen_family = "qwen"
                    updated[idx]["content"] = text[6:].strip()
                elif lower.startswith("/kisa "):
                    extra_instruction = " Yanıtı en fazla 3-4 kısa cümlede ver."
                    updated[idx]["content"] = text[6:].strip()
                elif lower.startswith("/detay "):
                    extra_instruction = " Konuyu madde madde, örneklerle ve en ince ayrıntısına kadar anlat."
                    updated[idx]["content"] = text[7:].strip()
                elif lower == "/komutlar":
                    return updated, extra_instruction, "__COMMANDS__"
            break

    return updated, extra_instruction, chosen_family


def build_model_order(chosen_family: str, messages: list[dict]) -> list[str]:
    """İsteğe ve içeriğe göre Qwen / Llama sırasını belirler."""
    last_text = ""
    for m in reversed(messages):
        if m.get("role") == "user" and isinstance(m.get("content"), str):
            last_text = m["content"].lower()
            break

    code_keywords = ["kod", "python", "html", "css", "js", "hata", "bug", "sql", "algoritma", "fonksiyon"]
    if any(k in last_text for k in code_keywords):
        return [
            "qwen/qwen3-32b:free",
            "meta-llama/llama-3.3-70b-instruct:free",
        ]

    if chosen_family == "llama":
        return [
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen3-32b:free",
        ]

    return [
        "qwen/qwen3-32b:free",
        "meta-llama/llama-3.3-70b-instruct:free",
    ]


def call_openrouter(api_key: str, model: str, messages: list[dict]) -> str | None:
    if not api_key:
        return None
    try:
        res = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": 0.4,
            },
            timeout=25,
        )
        if res.status_code == 200:
            data = res.json()
            reply = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
            )
            if reply and reply.strip():
                return reply.strip()
    except Exception:
        return None
    return None


@app.post("/chat")
def chat_endpoint(req: ChatRequest):
    processed_messages, extra_instruction, chosen_family = apply_custom_commands(
        req.messages, req.preferred_family
    )

    if chosen_family == "__COMMANDS__":
        return {
            "reply": (
                "**YİĞİT AI Sunucu Komutları:**\n"
                "* `/qwen <soru>` — Yanıtı Qwen öncelikli üretir.\n"
                "* `/llama <soru>` — Yanıtı Llama öncelikli üretir.\n"
                "* `/kisa <soru>` — Kısa ve öz yanıt verir.\n"
                "* `/detay <soru>` — Detaylı ve açıklamalı yanıt verir."
            ),
            "model_used": "yigitai-server-command",
        }

    system_msg = {"role": "system", "content": IDENTITY_RULE + extra_instruction}
    if processed_messages and processed_messages[0].get("role") == "system":
        processed_messages[0] = system_msg
    else:
        processed_messages.insert(0, system_msg)

    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
    model_order = build_model_order(chosen_family, processed_messages)

    for model_name in model_order:
        reply = call_openrouter(openrouter_key, model_name, processed_messages)
        if reply:
            return {"reply": reply, "model_used": model_name}

    return {
        "reply": "Şu an yanıt hattı meşgul; aynı soruyu bir kez daha gönderirsen hemen devam edebiliriz.",
        "model_used": "fallback-notice",
    }


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "YİĞİT AI Cloud Server"}
