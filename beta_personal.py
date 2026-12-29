"""Owner-only personal session/read access plus the testnet token tools page."""
import hmac
import json
import os
import re
from pathlib import Path
from typing import Annotated
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import FileResponse
from app import authenticated, CHAIN_ID, SESSION_TTL
from web3_read import wallet as read_wallet

ROOT = Path(__file__).resolve().parent / "api" / "public"
router = APIRouter()
CSP = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"

def configured_owner():
    try:
        raw = os.environ.get("SKAY_CONFIG_JSON", "")
        if not raw or len(raw) > 20000:
            return None
        config = json.loads(raw)
        owner = config.get("watch_address")
        if config.get("chain_id") != CHAIN_ID or not isinstance(owner, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}",owner) or int(owner,16)==0:
            return None
        return owner.lower()
    except (ValueError, TypeError, AttributeError):
        return None

def personal_owner(authorization):
    _, address = authenticated(authorization)
    owner = configured_owner()
    if owner is None or not hmac.compare_digest(address.lower(),owner):
        raise HTTPException(403,"Acceso personal reservado a la cartera configurada")
    return address

@router.get("/v1/personal/status", tags=["Tokens personales"])
def status(authorization: Annotated[str | None, Header()] = None):
    address = personal_owner(authorization)
    return {"authenticated":True,"address":address,"chain_id":CHAIN_ID,
            "mode":"test-only","read_only":True,"session_ttl_seconds":SESSION_TTL,
            "scope":"SIWE personal; read-only queries; no transaction or administration"}

@router.get("/v1/personal/wallet", tags=["Tokens personales"])
async def wallet(authorization: Annotated[str | None, Header()] = None):
    personal_owner(authorization)
    return await read_wallet(authorization)

@router.get("/tokens", include_in_schema=False)
def tokens():
    return FileResponse(ROOT/"tokens.html", headers={"Content-Security-Policy":CSP,"Cache-Control":"no-store"})

@router.get("/public/tokens.js", include_in_schema=False)
def tokens_js():
    return FileResponse(ROOT/"tokens.js",media_type="application/javascript")

@router.get("/public/status.css", include_in_schema=False)
def stylesheet():
    return FileResponse(ROOT/"status.css",media_type="text/css")

@router.get("/public/sky-artifact.json", include_in_schema=False)
def artifact():
    return FileResponse(ROOT/"sky-artifact.json",media_type="application/json")
