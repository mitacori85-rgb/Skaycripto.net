"""x402-inspired simulation only: no token, facilitator, RPC or settlement."""
import secrets
import time
from threading import Lock

from eth_account import Account
from eth_account.messages import encode_typed_data
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app import authenticated, request_origin, CHAIN_ID

router = APIRouter(prefix="/beta/x402", tags=["x402: simulación educativa"])
TTL = 120
MAX_CHALLENGES = 500
AMOUNT = "1000000"
RESOURCE = "/beta/x402/demo"
DOMAIN = "Skaycripto simulation - NO PAYMENT"
_lock = Lock()
_pending = {}


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Proof(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nonce: str = Field(pattern=r"^0x[0-9a-f]{64}$")
    signature: str = Field(pattern=r"^0x[0-9a-fA-F]{130}$")


def typed_data(address, origin, nonce, issued, expires):
    # Deliberately NOT TransferWithAuthorization, Permit, or any token domain.
    return {
        "types": {
            "EIP712Domain": [
                {"name": "name", "type": "string"},
                {"name": "version", "type": "string"},
                {"name": "chainId", "type": "uint256"},
            ],
            "SkaycriptoSimulation": [
                {"name": "payer", "type": "address"},
                {"name": "origin", "type": "string"},
                {"name": "resource", "type": "string"},
                {"name": "demoUnits", "type": "uint256"},
                {"name": "nonce", "type": "bytes32"},
                {"name": "validAfter", "type": "uint256"},
                {"name": "validBefore", "type": "uint256"},
            ],
        },
        "primaryType": "SkaycriptoSimulation",
        "domain": {"name": DOMAIN, "version": "1", "chainId": CHAIN_ID},
        "message": {"payer": address, "origin": origin, "resource": RESOURCE,
                    "demoUnits": AMOUNT, "nonce": nonce, "validAfter": issued,
                    "validBefore": expires},
    }


def _prune(now):
    for nonce, item in list(_pending.items()):
        if item["expires"] <= now:
            del _pending[nonce]


@router.get("/status")
def status():
    return {"mode": "simulation", "network": f"eip155:{CHAIN_ID}",
            "chain_id": CHAIN_ID, "scheme": "exact-demo", "settlement_enabled": False,
            "broadcast_enabled": False, "real_funds": False, "x402_wire_compatible": False,
            "signature_type": "EIP-712: SkaycriptoSimulation",
            "demo_units": AMOUNT, "ttl_seconds": TTL}


@router.post("/challenge", status_code=402)
def challenge(data: Empty, request: Request, authorization: str | None = Header(default=None)):
    session, address = authenticated(authorization)
    origin = request_origin(request)
    now = int(time.time())
    nonce = "0x" + secrets.token_hex(32)
    expires = now + TTL
    typed = typed_data(address, origin, nonce, now, expires)
    with _lock:
        _prune(now)
        if len(_pending) >= MAX_CHALLENGES:
            raise HTTPException(429, "Demasiados desafíos activos")
        # Only one outstanding simulation per session.
        for old, item in list(_pending.items()):
            if item["session"] == session:
                del _pending[old]
        _pending[nonce] = {"session": session, "address": address, "origin": origin,
                           "issued": now, "expires": expires, "attempts": 0, "typed": typed}
    return JSONResponse(status_code=402, headers={"Cache-Control": "no-store"},
                        content={**status(), "nonce": nonce, "issued_at": now,
                                 "expires_at": expires, "typed_data": typed,
                                 "message": "Firma de simulación; no autoriza pagos."})


@router.post("/verify")
def verify(data: Proof, request: Request, authorization: str | None = Header(default=None)):
    session, address = authenticated(authorization)
    origin = request_origin(request)
    with _lock:
        now = time.time()
        _prune(now)
        item = _pending.get(data.nonce)
        if (not item or item["session"] != session or item["address"] != address
                or item["origin"] != origin or now < item["issued"]):
            raise HTTPException(401, "Desafío inválido, caducado o utilizado")
        try:
            signer = Account.recover_message(encode_typed_data(full_message=item["typed"]),
                                             signature=data.signature)
            valid = signer.lower() == address.lower()
        except Exception:
            valid = False
        if not valid:
            item["attempts"] += 1
            if item["attempts"] >= 3:
                del _pending[data.nonce]
            raise HTTPException(401, "Firma de simulación inválida")
        if time.time() >= item["expires"]:
            del _pending[data.nonce]
            raise HTTPException(401, "Desafío caducado")
        del _pending[data.nonce]
    return {**status(), "verified": True, "simulated_receipt": secrets.token_hex(16),
            "paid": False, "settled": False, "transaction_hash": None}
