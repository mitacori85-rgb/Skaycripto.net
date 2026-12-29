"""Optional staging-only Cloudflare Workers AI adapter. No automatic inference."""
import hmac
import os
import re
from threading import Lock
import httpx
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/ai", tags=["Workers AI (experimental)"])
MODEL = "@cf/meta/llama-3.1-8b-instruct"
MAX_CALLS = 5  # per process lifetime; not a billing cap
_lock = Lock()
_calls = 0

class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=1000)

def configured():
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
    token = os.getenv("CLOUDFLARE_API_TOKEN", "")
    return bool(re.fullmatch(r"[0-9a-f]{32}", account) and token)

def authorized(key):
    admin = os.getenv("SKAY_AI_ADMIN_KEY", "")
    if len(admin) < 32 or not key or not hmac.compare_digest(key.encode(), admin.encode()):
        raise HTTPException(401, "Credencial administrativa requerida")
    if not configured():
        raise HTTPException(503, "Cloudflare no configurado")

def enabled():
    return os.getenv("SKAY_AI_ENABLED", "false").lower() == "true"

@router.get("/status")
def status():
    return {"provider": "cloudflare-workers-ai", "configured": configured(),
            "inference_enabled": enabled(), "model": MODEL,
            "connected": None, "mode": "experimental", "automatic_calls": False}

async def fetch(method, path, **kwargs):
    account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/{path}"
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=False, trust_env=False) as client:
            result = await client.request(method, url, headers={
                "Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"]
            }, **kwargs)
        if result.status_code in (401, 403):
            raise HTTPException(502, "Cloudflare denegó el acceso")
        if result.status_code == 429:
            raise HTTPException(503, "Cloudflare limitó la solicitud")
        result.raise_for_status()
        data = result.json()
        if not isinstance(data, dict) or data.get("success") is not True:
            raise ValueError("Invalid provider response")
        return data
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Cloudflare no disponible") from None

@router.get("/permissions")
async def permissions(x_skay_ai_key: str | None = Header(default=None)):
    """Read model metadata only; proves read access, not inference permission."""
    authorized(x_skay_ai_key)
    await fetch("GET", "models/search")
    return {"connected": True, "metadata_access": True,
            "inference_permission_verified": False, "inference_executed": False}

async def infer(data, key, task):
    global _calls
    authorized(key)
    if not enabled():
        raise HTTPException(503, "Inferencia desactivada por control de consumo")
    with _lock:
        if _calls >= MAX_CALLS:
            raise HTTPException(429, "Cupo de pruebas agotado")
        _calls += 1
    result = await fetch("POST", "run/" + MODEL, json={
        "messages": [{"role":"system","content":task},
                     {"role":"user","content":data.prompt}],
        "max_tokens":128, "stream":False
    })
    payload = result.get("result")
    if not isinstance(payload, dict) or not isinstance(payload.get("response"), str):
        raise HTTPException(502, "Respuesta de IA inválida")
    return {"mode":"experimental", "model":MODEL, "response":payload["response"],
            "verified":False, "transactions":False}

@router.post("/chat")
async def chat(data: Prompt, x_skay_ai_key: str | None = Header(default=None)):
    return await infer(data, x_skay_ai_key, "Asistente educativo. No solicites secretos ni recomiendes transacciones.")

@router.post("/security")
async def security(data: Prompt, x_skay_ai_key: str | None = Header(default=None)):
    return await infer(data, x_skay_ai_key, "Analiza alertas ficticias de forma defensiva e informativa. No certifiques seguridad.")

@router.post("/blockchain")
async def blockchain(data: Prompt, x_skay_ai_key: str | None = Header(default=None)):
    return await infer(data, x_skay_ai_key, "Explica Ethereum Sepolia de prueba. No ofrezcas recomendaciones financieras ni afirmes consultar la cadena.")
