"""Read-only service credential; separate from SIWE sessions and AI keys."""
import hashlib
import hmac
import os
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_PATTERN = re.compile(r"sky_beta_[A-Za-z0-9_-]{43}")
_bearer = HTTPBearer(auto_error=False, scheme_name="SkaycriptoServiceBearer",
                     description="Private Railway service token; expires at configured UTC deadline; Sepolia read-only.")

def _matches(candidate: str, expected: str) -> bool:
    if not _PATTERN.fullmatch(candidate) or not _PATTERN.fullmatch(expected):
        return False
    return hmac.compare_digest(hashlib.sha256(candidate.encode()).digest(),
                               hashlib.sha256(expected.encode()).digest())

def token_expiry():
    """Return a timezone-aware deadline; missing or malformed configuration fails closed."""
    raw = os.getenv("SKAYCRIPTO_API_TOKEN_EXPIRES_AT", "")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", raw):
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None

def token_active():
    expiry = token_expiry()
    return expiry is not None and datetime.now(timezone.utc) < expiry

def require_read_token(request: Request,
                       credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)):
    expected = os.getenv("SKAYCRIPTO_API_TOKEN", "")
    if (len(request.headers.getlist("authorization")) != 1 or credentials is None
            or credentials.scheme.lower() != "bearer"
            or not token_active()
            or not _matches(credentials.credentials, expected)):
        raise HTTPException(401, "Credencial de servicio ausente o inválida",
                            headers={"WWW-Authenticate": "Bearer"})
    if request.method != "GET":
        raise HTTPException(403, "Token de solo lectura")

def service_router(network, wallet, collections):
    router = APIRouter(prefix="/v1/service", tags=["Servicio privado: solo lectura"],
                       dependencies=[Depends(require_read_token)])

    @router.get("/status")
    def status():
        return {"authenticated": True, "credential_type": "service", "scope": "read:sepolia",
                "chain_id": 11155111, "read_only": True, "broadcast_enabled": False,
                "wallet_identity_verified": False,
                "expires_at": os.getenv("SKAYCRIPTO_API_TOKEN_EXPIRES_AT")}

    @router.get("/network")
    async def network_status():
        return await network()

    @router.get("/wallet")
    async def wallet_status():
        return await wallet()

    @router.get("/collections")
    def demo_collections():
        return collections()

    return router

def skayscan_router(network, shield, probe):
    """Branded private API; reuse the existing expiring read-only service bearer."""
    router = APIRouter(prefix="/v1/skayscan", tags=["SkayScan · Sepolia"],
                       dependencies=[Depends(require_read_token)])

    @router.get("/status")
    def status():
        enabled = os.getenv("ETHERSCAN_V2_ENABLED", "false").lower() == "true"
        configured = bool(re.fullmatch(r"[A-Za-z0-9_-]{8,128}", os.getenv("ETHERSCAN_API_KEY", "")))
        return {"service": "SkayScan", "chain_id": 11155111, "network": "sepolia",
                "read_only": True, "broadcast_enabled": False,
                "provider": "etherscan-v2", "provider_state": (
                    "disabled" if not enabled else "configured_unverified" if configured else "missing_key"),
                "provider_connected": False, "quantum_shield": "experimental-off-chain"}

    @router.get("/network")
    async def network_status():
        return {"service": "SkayScan", **await network()}

    @router.get("/block/latest")
    async def latest_block():
        return {"service": "SkayScan", **await probe()}

    @router.get("/shield")
    def shield_status():
        return {"service": "SkayScan", **shield()}

    return router
