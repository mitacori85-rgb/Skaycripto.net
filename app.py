"""Skaycripto test-only API. No transactions, custody or real funds."""
import hashlib
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct
from eth_utils import is_address, to_checksum_address
from fastapi import FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

CHAIN_ID = 11155111
CHALLENGE_TTL = 300
SESSION_TTL = 900
MAX_ENTRIES = 1000
MAX_SIGNATURE_ATTEMPTS = 3
RPC_URL = os.getenv("SEPOLIA_RPC_URL", "https://ethereum-sepolia-rpc.publicnode.com")
ORIGIN = os.getenv("PUBLIC_ORIGIN") or (
    "https://" + os.environ["RAILWAY_PUBLIC_DOMAIN"] if os.getenv("RAILWAY_PUBLIC_DOMAIN") else "http://localhost:8000"
)
origin = urlsplit(ORIGIN)
if (origin.scheme not in ("https", "http") or not origin.hostname or origin.username or
    origin.password or origin.path or origin.query or origin.fragment or
    (origin.scheme == "http" and origin.hostname not in ("localhost", "127.0.0.1"))):
    raise RuntimeError("Invalid PUBLIC_ORIGIN")
# The platform domain stays canonical. The known custom domain is explicitly
# allowlisted only for this existing staging service; never trust arbitrary Host.
STAGING_ORIGINS = frozenset({
    "https://skaycripto-api-staging.up.railway.app",
    "https://api.skaycripto.net",
})

def allowed_origins_for(configured_origin):
    # Railway can expose either service domain as RAILWAY_PUBLIC_DOMAIN.
    return set(STAGING_ORIGINS) if configured_origin in STAGING_ORIGINS else {configured_origin}

ALLOWED_ORIGINS = allowed_origins_for(ORIGIN)
DEFAULT_ORIGIN = ("https://skaycripto-api-staging.up.railway.app"
                  if ORIGIN in STAGING_ORIGINS and not os.getenv("PUBLIC_ORIGIN") else ORIGIN)

def request_origin(request):
    candidate = request.headers.get("origin", DEFAULT_ORIGIN)
    if candidate not in ALLOWED_ORIGINS:
        raise HTTPException(403, "Origen de acceso no autorizado")
    return candidate

if not RPC_URL.startswith("https://"):
    raise RuntimeError("Sepolia RPC must use HTTPS")

app = FastAPI(title="Skaycripto Lab API", version="0.1.0")
lock = threading.Lock()
challenges = {}
sessions = {}


def prune(now):
    for collection in (challenges, sessions):
        for key, item in list(collection.items()):
            if item["expires"] <= now:
                del collection[key]


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def authenticated(authorization):
    if not authorization or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", authorization):
        raise HTTPException(401, "Sesion requerida", headers={"WWW-Authenticate": "Bearer"})
    key = digest(authorization[7:])
    with lock:
        prune(time.time())
        item = sessions.get(key)
        if not item:
            raise HTTPException(401, "Sesion invalida o expirada")
        return key, item["address"]


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


class Wallet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    address: str = Field(min_length=42, max_length=42)


class SignedChallenge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nonce: str = Field(pattern=r"^[0-9a-f]{32}$")
    message: str = Field(min_length=1, max_length=2048)
    signature: str = Field(pattern=r"^0x[0-9a-fA-F]{130}$")


@app.get("/")
def root():
    return {"service": "Skaycripto Lab API", "mode": "test-only", "documentation": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok", "mode": "test-only", "version": app.version}


@app.get("/sepolia/status")
async def sepolia_status():
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
            async def rpc(method, request_id):
                result = await client.post(RPC_URL, json={
                    "jsonrpc": "2.0", "id": request_id, "method": method, "params": []
                })
                result.raise_for_status()
                payload = result.json()
                if payload.get("id") != request_id or "error" in payload:
                    raise ValueError("RPC error")
                return int(payload["result"], 16)
            chain = await rpc("eth_chainId", 1)
            if chain != CHAIN_ID:
                raise ValueError("Wrong network")
            block = await rpc("eth_blockNumber", 2)
            if block <= 0:
                raise ValueError("Invalid block")
        return {"connected": True, "chain_id": chain, "block_number": block, "network": "sepolia"}
    except Exception:
        raise HTTPException(503, "Sepolia no disponible")


@app.post("/auth/nonce")
def nonce(data: Wallet, request: Request):
    if not is_address(data.address) or int(data.address, 16) == 0:
        raise HTTPException(422, "Direccion invalida")
    selected_origin = request_origin(request)
    address = to_checksum_address(data.address)
    now = int(time.time())
    value = secrets.token_hex(16)
    # Server constructs the exact ERC-4361 message. No arbitrary message is accepted.
    message = (
        f"{selected_origin} wants you to sign in with your Ethereum account:\n"
        f"{address}\n\n"
        "Skaycripto Lab test login only. No transaction or payment.\n\n"
        f"URI: {selected_origin}\nVersion: 1\nChain ID: {CHAIN_ID}\n"
        f"Nonce: {value}\nIssued At: {utc(now)}\nExpiration Time: {utc(now + CHALLENGE_TTL)}"
    )
    with lock:
        prune(now)
        if len(challenges) >= MAX_ENTRIES:
            raise HTTPException(429, "Demasiados desafios activos")
        challenges[value] = {"message": message, "address": address, "origin": selected_origin,
                             "expires": now + CHALLENGE_TTL, "attempts": 0}
    return {"nonce": value, "message": message, "expires_in": CHALLENGE_TTL}


@app.post("/auth/verify")
def verify(data: SignedChallenge, request: Request):
    selected_origin = request_origin(request)
    with lock:
        prune(time.time())
        challenge = challenges.get(data.nonce)
        if not challenge or data.message != challenge["message"] or challenge["origin"] != selected_origin:
            raise HTTPException(401, "Desafio invalido o expirado")
        try:
            signer = Account.recover_message(encode_defunct(text=data.message), signature=data.signature)
            signature_ok = signer.lower() == challenge["address"].lower()
        except Exception:
            signature_ok = False
        if not signature_ok:
            challenge["attempts"] += 1
            if challenge["attempts"] >= MAX_SIGNATURE_ATTEMPTS:
                del challenges[data.nonce]
            raise HTTPException(401, "Firma invalida")
        if len(sessions) >= MAX_ENTRIES:
            raise HTTPException(429, "Demasiadas sesiones activas")
        if challenge["expires"] <= time.time():
            del challenges[data.nonce]
            raise HTTPException(401, "Desafio expirado")
        del challenges[data.nonce]
        token = secrets.token_urlsafe(32)
        sessions[digest(token)] = {"address": signer, "expires": time.time() + SESSION_TTL}
    return {"access_token": token, "token_type": "Bearer", "expires_in": SESSION_TTL}


@app.get("/auth/me")
def me(authorization: str | None = Header(default=None)):
    _, address = authenticated(authorization)
    return {"address": address, "chain_id": CHAIN_ID, "mode": "test-only"}


@app.post("/auth/logout", status_code=204)
def logout(authorization: str | None = Header(default=None)):
    key, _ = authenticated(authorization)
    with lock:
        sessions.pop(key, None)
    return Response(status_code=204)

