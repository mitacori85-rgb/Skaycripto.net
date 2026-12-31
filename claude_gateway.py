"""Opt-in Anthropic adapter for Cloudflare AI Gateway. No automatic inference."""
import hmac
import json
import os
import re
from threading import Lock

import httpx
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/ai/claude", tags=["Claude (experimental)"])
MODEL = "claude-sonnet-4-5"
GATEWAY = "skaycripto-ai-gateway-beta"
MAX_CALLS = 3  # per process, not a billing cap
MAX_RESPONSE = 65536
_lock = Lock()
_calls = 0


class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=1000)


def mock_mode():
    return os.getenv("AI_MOCK_MODE", "true").lower() != "false"


def enabled():
    return not mock_mode() and os.getenv("SKAY_CLAUDE_ENABLED", "false").lower() == "true"


def configured():
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
    gateway = os.getenv("CLOUDFLARE_AI_GATEWAY_ID", GATEWAY)
    alias = os.getenv("AI_GATEWAY_ID", GATEWAY)
    return bool(re.fullmatch(r"[0-9a-f]{32}", account) and gateway == GATEWAY and alias == GATEWAY
                and os.getenv("CLOUDFLARE_AI_GATEWAY_TOKEN")
                and os.getenv("ANTHROPIC_API_KEY"))


def authorize(key):
    admin = os.getenv("SKAY_AI_ADMIN_KEY", "")
    if len(admin) < 32 or not key or not hmac.compare_digest(key.encode(), admin.encode()):
        raise HTTPException(401, "Credencial administrativa requerida")



@router.get("/status")
def status():
    return {"provider": "anthropic-via-cloudflare-ai-gateway",
            "model": MODEL, "gateway": GATEWAY, "configured": configured(),
            "inference_enabled": enabled(), "connected": None,
            "automatic_calls": False, "mock_mode": mock_mode(), "mode": "experimental"}


async def request_claude(prompt):
    if not enabled() or not configured():
        raise HTTPException(503, "Acceso externo desactivado o no configurado")
    account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    url = f"https://gateway.ai.cloudflare.com/v1/{account}/{GATEWAY}/anthropic/v1/messages"
    headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"],
               "cf-aig-authorization": "Bearer " + os.environ["CLOUDFLARE_AI_GATEWAY_TOKEN"],
               "anthropic-version": "2023-06-01",
               "content-type": "application/json",
               "cf-aig-collect-log": "false"}
    data = {"model": MODEL, "max_tokens": 128, "stream": False,
            "system": "Asistente educativo de Skaycripto Sepolia. No solicites secretos, no recomiendes transacciones y no certifiques seguridad.",
            "messages": [{"role": "user", "content": prompt}]}
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=False, trust_env=False) as client:
            async with client.stream("POST", url, headers=headers, json=data) as response:
                if response.status_code in (401, 403):
                    raise HTTPException(502, "Gateway o proveedor denegó el acceso")
                if response.status_code == 429:
                    raise HTTPException(503, "Gateway o proveedor limitó la solicitud")
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE:
                        raise ValueError("Oversized response")
        payload = json.loads(body)
        if not isinstance(payload, dict) or payload.get("type") != "message":
            raise ValueError("Invalid message")
        content = payload.get("content")
        if not isinstance(content, list):
            raise ValueError("Invalid content")
        texts = [block["text"] for block in content
                 if isinstance(block, dict) and block.get("type") == "text"
                 and isinstance(block.get("text"), str)]
        if not texts:
            raise ValueError("Missing text")
        return "\n".join(texts)
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Respuesta de Claude no disponible") from None


@router.post("/chat")
async def chat(data: Prompt, x_skay_ai_key: str | None = Header(default=None)):
    global _calls
    authorize(x_skay_ai_key)
    if mock_mode():
        return {"mode": "mock", "model": MODEL, "response": "Respuesta simulada local; sin inferencia.",
                "simulated": True, "verified": False, "transactions": False}
    if not configured():
        raise HTTPException(503, "Claude no configurado")
    if not enabled():
        raise HTTPException(503, "Inferencia Claude desactivada")
    with _lock:
        if _calls >= MAX_CALLS:
            raise HTTPException(429, "Cupo de pruebas Claude agotado")
        _calls += 1
    text = await request_claude(data.prompt)
    return {"model": MODEL, "mode": "experimental", "response": text,
            "verified": False, "transactions": False}
