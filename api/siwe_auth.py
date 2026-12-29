"""EIP-4361 sign-in with Ethereum, restricted to Sepolia and one staging origin.
In-memory challenges and sessions intentionally expire on restart (single worker).
No transaction, seed phrase, contract-wallet/EIP-1271 support or private-key input.
"""
import hashlib
import re
import secrets
import time
from datetime import datetime, timezone
from threading import Lock
from urllib.parse import urlsplit

from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, ConfigDict, Field

class Challenge(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    address: str = Field(pattern=r"^0x[0-9a-fA-F]{40}$")

class Proof(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    nonce: str = Field(pattern=r"^[a-f0-9]{32}$")
    signature: str = Field(pattern=r"^0x[0-9a-fA-F]{130}$")

def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def install_siwe(app: FastAPI, origin: str, gate):
    u = urlsplit(origin)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.path not in ("", "/") or u.query or u.fragment:
        raise ValueError("SIWE origin must be a fixed HTTPS origin")
    domain = u.netloc
    uri = f"https://{domain}"
    lock = Lock()
    pending = {}
    sessions = {}

    def prune(now):
        for table in (pending, sessions):
            for key in list(table):
                if table[key][-1] <= now:
                    del table[key]

    @app.post("/v1/siwe/challenge")
    def challenge(req: Challenge):
        gate.check()
        from eth_utils import to_checksum_address
        address = to_checksum_address(req.address)
        if int(address, 16) == 0:
            raise HTTPException(422, "Invalid address")
        now = int(time.time())
        nonce = secrets.token_hex(16)
        expires = now + 300
        message = (
            f"{domain} wants you to sign in with your Ethereum account:\n{address}\n\n"
            "Sign in to Skaycripto staging only. No transaction or payment.\n\n"
            f"URI: {uri}\nVersion: 1\nChain ID: 11155111\nNonce: {nonce}\n"
            f"Issued At: {iso(now)}\nExpiration Time: {iso(expires)}"
        )
        with lock:
            prune(now)
            if len(pending) >= 512:
                raise HTTPException(429, "Challenge capacity reached")
            pending[nonce] = (address, message, expires)
        return {"nonce": nonce, "message": message, "expires_at": iso(expires), "chain_id":11155111}

    @app.post("/v1/siwe/verify")
    def verify(req: Proof):
        gate.check()
        now = int(time.time())
        with lock:
            prune(now)
            entry = pending.pop(req.nonce, None)
        if not entry:
            raise HTTPException(401, "Challenge missing, expired or already used")
        address, message, expires = entry
        try:
            recovered = Account.recover_message(encode_defunct(text=message), signature=req.signature)
        except Exception:
            raise HTTPException(401,"Invalid signature") from None
        if recovered.lower() != address.lower() or expires <= int(time.time()):
            raise HTTPException(401, "Invalid signature or expired challenge")
        token = secrets.token_urlsafe(32)
        expires = int(time.time()) + 900
        digest = hashlib.sha256(token.encode()).hexdigest()
        with lock:
            prune(int(time.time()))
            if len(sessions) >= 512:
                raise HTTPException(429,"Session capacity reached")
            sessions[digest] = (address, expires)
        return {"access_token":token,"token_type":"Bearer","expires_in":900,"address":address,"chain_id":11155111}

    def lookup_session(authorization: str | None):
        """Resolve a live session without disclosing the bearer token."""
        if not authorization or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", authorization):
            raise HTTPException(401,"Bearer token required")
        digest = hashlib.sha256(authorization[7:].encode()).hexdigest()
        with lock:
            prune(int(time.time()))
            entry = sessions.get(digest)
        if not entry:
            raise HTTPException(401,"Invalid or expired session")
        return entry

    @app.get("/v1/siwe/me")
    def me(authorization: str | None = Header(default=None)):
        gate.check()
        entry = lookup_session(authorization)
        return {"authenticated":True,"address":entry[0],"chain_id":11155111,"scope":"staging sign-in; personal read access only for configured wallet"}

    @app.post("/v1/siwe/logout")
    def logout(authorization: str | None = Header(default=None)):
        gate.check()
        if not authorization or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", authorization):
            raise HTTPException(401,"Bearer token required")
        digest = hashlib.sha256(authorization[7:].encode()).hexdigest()
        with lock:
            prune(int(time.time()))
            entry=sessions.pop(digest,None)
        if not entry:
            raise HTTPException(401,"Invalid or expired session")
        return {"authenticated":False}

    return lookup_session
