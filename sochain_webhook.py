"""Authenticated, testnet-only SoChain event reception; no custody or settlement."""
import hashlib
import hmac
import json
import logging
import os
import re
import time
from threading import Lock

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(tags=["SoChain testnet"])
logger = logging.getLogger("uvicorn.error")
MAX_BODY = 8192
MAX_EVENTS = 10000
RETENTION = 86400
seen = {}
lock = Lock()


def valid_signature(body: bytes, header: str, secret: str) -> bool:
    if len(header) > 256:
        return False
    match = re.fullmatch(r"t=([0-9]{1,12}),\s*v1=([a-fA-F0-9]{64})", header)
    if not match:
        return False
    timestamp, digest = match.groups()
    if abs(time.time() - int(timestamp)) > 300:
        return False
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, digest.lower())


@router.post("/hooks/sochain")
async def receive_sochain(request: Request):
    secret = os.getenv("SOCHAIN_WEBHOOK_SECRET", "")
    if not secret:
        raise HTTPException(503, "Webhook not configured")
    signatures = request.headers.getlist("sochain-signature")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY:
            raise HTTPException(413, "Payload too large")
    if len(signatures) != 1 or not valid_signature(bytes(body), signatures[0], secret):
        raise HTTPException(401, "Invalid signature")
    try:
        event = json.loads(body)
    except (ValueError, UnicodeError):
        raise HTTPException(400, "Invalid JSON")
    if not isinstance(event, dict) or not isinstance(event.get("data"), dict):
        raise HTTPException(422, "Invalid event")
    kind, data = event.get("type"), event["data"]
    if request.headers.getlist("sochain-event") != [kind]:
        raise HTTPException(422, "Event header mismatch")
    if kind == "webhook.verify":
        challenge = data.get("challenge")
        if not isinstance(challenge, str) or not 1 <= len(challenge) <= 512:
            raise HTTPException(422, "Invalid challenge")
        return {"challenge": challenge}
    if kind != "address.transaction" or event.get("network") != "BTCTEST":
        raise HTTPException(422, "Only BTCTEST address events supported")
    event_id = event.get("id")
    txid, address, confirmations = data.get("hash"), data.get("address"), data.get("confirmations")
    if (not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", event_id)
        or not isinstance(txid, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", txid)
        or not isinstance(address, str) or not re.fullmatch(r"[A-Za-z0-9]{14,100}", address)
        or type(confirmations) is not int or confirmations < 0
        or type(event.get("created")) is not int):
        raise HTTPException(422, "Invalid event fields")
    for field in ("value_received", "value_sent", "balance_change"):
        value = data.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,16}(?:\.[0-9]{1,8})?", value):
            raise HTTPException(422, "Invalid amount")
        if field != "balance_change" and value.startswith("-"):
            raise HTTPException(422, "Invalid amount")
    now = time.monotonic()
    with lock:
        if event_id in seen and now - seen[event_id] < RETENTION:
            return {"accepted": True, "duplicate": True, "testnet": True}
        if len(seen) >= MAX_EVENTS:
            for key in [key for key, ts in seen.items() if now - ts >= RETENTION]:
                del seen[key]
            if len(seen) >= MAX_EVENTS:
                raise HTTPException(503, "Event buffer full")
        logger.info("SoChain testnet event accepted: id=%s confirmations=%d", event_id, confirmations)
        seen[event_id] = now
    return {"accepted": True, "duplicate": False, "testnet": True, "settlement": False}
