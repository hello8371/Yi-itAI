import os
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="YiğitAI Cloud Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    messages: list[dict]
    preferred_family: str = "qwen"  # "qwen" veya "llama"


def call_provider(url: str, api_key: str, model: str, messages: list[dict]) -> str | None:
    if not api_key:
        return None
    try:
        res = requests.post(
            url,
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
            content = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
            )
            if content and content.strip():
                return content.strip()
    except Exception:
        return None
    return None


@app.post("/chat")
def chat_endpoint(req: ChatRequest):
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")

    if req.preferred_family.lower() == "llama":
        models = [
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen3-32b:free",
        ]
    else:
        models = [
            "qwen/qwen3-32b:free",
            "meta-llama/llama-3.3-70b-instruct:free",
        ]

    for model_name in models:
        reply = call_provider(
            url="https://openrouter.ai/api/v1/chat/completions",
            api_key=openrouter_key,
            model=model_name,
            messages=req.messages,
        )
        if reply:
            return {"reply": reply, "model_used": model_name}

    raise HTTPException(status_code=503, detail="Sunucu modelleri şu an yanıt veremiyor.")


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "YiğitAI Cloud Server"}
