"""Etherscan MCP for the Sepolia lab only; no generic tool proxy or secrets in responses."""
import asyncio
import json
import math
import os
import re
import time
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Header, HTTPException, Path, Query

from app import CHAIN_ID, authenticated

router = APIRouter(prefix="/beta/web3/etherscan", tags=["Etherscan MCP · Sepolia"])
KEYLESS = "https://mcp-keyless.etherscan.io/mcp"
AUTH = "https://mcp.etherscan.io/mcp"
PROTOCOL = "2025-11-25"
ADDRESS = r"^0x[0-9a-fA-F]{40}$"
HASH = r"^0x[0-9a-fA-F]{64}$"
TOOLS = frozenset({
    "get_supported_chains", "get_native_balance", "get_transactions",
    "get_token_transfers", "get_contract_source", "get_contract_abi",
    "get_transaction_status", "get_logs",
})
MAX_BYTES = 1_000_000
ZERO = "0x" + "0" * 40
_slot = asyncio.Semaphore(1)
_budget_lock = asyncio.Lock()
_window = {"since": 0.0, "calls": 0}
_status_lock = asyncio.Lock()
_status_cache = {"until": 0.0, "data": None}
# Provider quota is separate from our local per-minute budget. No retries during cooldown.
_cooldown = {}


def unavailable():
    return HTTPException(503, "Etherscan MCP no disponible o respuesta inválida")


class ProviderLimit(HTTPException):
    """A verified provider-side quota, not a transport outage."""
    def __init__(self, scope="unknown", retry_after=None):
        self.scope = scope if scope in ("hourly", "daily", "unknown") else "unknown"
        default = {"hourly": 3600, "daily": 86400, "unknown": 60}[self.scope]
        self.wait = max(1, min(86400, retry_after if type(retry_after) is int else default))
        super().__init__(429, detail={"code": "etherscan_rate_limited",
            "scope": self.scope, "retry_after_seconds": self.wait,
            "fallback_endpoint": "/sepolia/status"},
            headers={"Retry-After": str(self.wait)})


def quota_from_data(data):
    if isinstance(data, dict) and isinstance(data.get("details"), dict):
        details = data["details"]
        if str(details.get("httpStatus")) == "429":
            raise ProviderLimit(details.get("rateLimitScope", "unknown"))


def cooldown(mode):
    item = _cooldown.get(mode)
    if item:
        remaining = math.ceil(item[0] - time.monotonic())
        if remaining > 0:
            return ProviderLimit(item[1], remaining)
        _cooldown.pop(mode, None)
    return None


def configuration():
    mode = os.getenv("ETHERSCAN_MCP_MODE", "keyless").lower()
    if mode == "disabled":
        raise HTTPException(503, "Etherscan MCP deshabilitado")
    if mode == "keyless":
        return mode, KEYLESS, {}
    if mode == "authenticated":
        key = os.getenv("ETHERSCAN_API_KEY", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", key):
            raise HTTPException(503, "Etherscan MCP autenticado no configurado")
        return mode, AUTH, {"Authorization": "Bearer " + key}
    raise HTTPException(503, "Modo Etherscan MCP inválido")


async def reserve():
    async with _budget_lock:
        now = time.monotonic()
        if now - _window["since"] >= 60:
            _window.update(since=now, calls=0)
        if _window["calls"] >= 6:
            raise HTTPException(429, "Límite MCP de pruebas", headers={"Retry-After": "60"})
        _window["calls"] += 1


def decode_message(raw, media_type, expected_id):
    """Parse JSON or one matching SSE data event; never execute server instructions."""
    if media_type == "application/json":
        candidates = [raw]
    elif media_type == "text/event-stream":
        events, data = [], []
        for line in raw.splitlines():
            if not line:
                if data:
                    events.append(b"\n".join(data))
                    data = []
            elif line.startswith(b"data:"):
                data.append(line[5:].lstrip(b" "))
        if data:
            events.append(b"\n".join(data))
        candidates = events
    else:
        raise ValueError("unexpected media type")
    for candidate in candidates:
        obj = json.loads(candidate)
        if isinstance(obj, dict) and type(obj.get("id")) is int and obj["id"] == expected_id:
            if obj.get("jsonrpc") != "2.0" or "error" in obj or not isinstance(obj.get("result"), dict):
                raise ValueError("invalid MCP result")
            return obj["result"]
    raise ValueError("response missing")


class Mcp:
    def __init__(self, client, url, auth_headers):
        self.client, self.url = client, url
        self.headers = {**auth_headers, "Accept": "application/json, text/event-stream",
                        "Content-Type": "application/json"}
        self.next_id = 0

    async def send(self, method, params, notification=False):
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            self.next_id += 1
            body["id"] = self.next_id
        async with self.client.stream("POST", self.url, headers=self.headers, json=body) as res:
            if res.status_code == 429:
                retry = res.headers.get("Retry-After", "")
                raise ProviderLimit(retry_after=int(retry) if retry.isascii() and retry.isdigit() and len(retry) <= 6 else None)
            res.raise_for_status()
            if method == "initialize":
                session = res.headers.get("Mcp-Session-Id")
                if session:
                    if not re.fullmatch(r"[!-~]{1,256}", session):
                        raise ValueError("invalid session")
                    self.headers["Mcp-Session-Id"] = session
            if notification:
                if res.status_code not in (200, 202, 204):
                    raise ValueError("notification rejected")
                return None
            raw = bytearray()
            async for chunk in res.aiter_bytes():
                raw.extend(chunk)
                if len(raw) > MAX_BYTES:
                    raise ValueError("response too large")
            return decode_message(bytes(raw), res.headers.get("content-type", "").split(";")[0].strip().lower(), self.next_id)

    async def initialize(self):
        result = await self.send("initialize", {
            "protocolVersion": PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "skaycripto-sepolia", "version": "0.6.5"},
        })
        version = result.get("protocolVersion")
        if version not in (PROTOCOL, "2025-06-18", "2025-03-26"):
            raise ValueError("unsupported MCP protocol")
        self.headers["MCP-Protocol-Version"] = version
        await self.send("notifications/initialized", {}, notification=True)

    async def tool(self, name, params):
        if name not in TOOLS:
            raise ValueError("forbidden tool")
        args = {} if name == "get_supported_chains" else {**params, "chainid": str(CHAIN_ID)}
        result = await self.send("tools/call", {"name": name, "arguments": args})
        # MCP tool errors can carry an upstream HTTP 429 in JSON text even
        # when the transport HTTP status is 200. Never expose raw provider text.
        structured = result.get("structuredContent", {})
        if isinstance(structured, dict) and isinstance(structured.get("data"), dict):
            data = structured["data"]
        else:
            content = result.get("content")
            if not isinstance(content, list) or len(content) != 1 or content[0].get("type") != "text":
                raise ValueError("unexpected content")
            data = json.loads(content[0]["text"])
        quota_from_data(data)
        if result.get("isError") or not isinstance(data, dict) or data.get("ok") is not True or "result" not in data:
            raise ValueError("tool failed")
        # Etherscan reports some empty histories as status=0 with an explicit empty list.
        if str(data.get("status", "1")) != "1" and data["result"] != []:
            raise ValueError("API error")
        return data["result"]


async def run_tools(calls):
    mode, url, headers = configuration()
    limited = cooldown(mode)
    if limited:
        raise limited
    try:
        async with asyncio.timeout(22):
            async with _slot:
                limited = cooldown(mode)
                if limited:
                    raise limited
                await reserve()
                try:
                    async with httpx.AsyncClient(timeout=7, follow_redirects=False) as client:
                        mcp = Mcp(client, url, headers)
                        try:
                            await mcp.initialize()
                            results = [await mcp.tool(name, args) for name, args in calls]
                        finally:
                            if "Mcp-Session-Id" in mcp.headers:
                                try:
                                    await client.delete(url, headers=mcp.headers, timeout=2)
                                except httpx.HTTPError:
                                    pass
                        return mode, results
                except ProviderLimit as exc:
                    _cooldown[mode] = (time.monotonic()+exc.wait, exc.scope)
                    _status_cache.update(until=0, data=None, mode=mode)
                    raise
    except (TimeoutError, httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
        raise unavailable() from None


def envelope(mode, **fields):
    return {"provider": "etherscan-mcp", "mode": mode, "network": "sepolia",
            "chain_id": CHAIN_ID, "read_only": True, **fields}


async def query(name, params):
    mode, values = await run_tools([(name, params)])
    return envelope(mode, tool=name, result=values[0])


def limited_status(mode, exc):
    return envelope(mode, connected=False, state="rate_limited", sepolia_supported=None,
                    live_balance_probe=False, rate_limit_scope=exc.scope,
                    retry_after_seconds=exc.wait, checked_at=int(time.time()),
                    fallback_endpoint="/sepolia/status", tools=sorted(TOOLS))


@router.get("/status")
async def status():
    mode, _, _ = configuration()
    async with _status_lock:
        limited = cooldown(mode)
        if limited:
            return limited_status(mode, limited)
        if _status_cache["until"] > time.monotonic() and _status_cache.get("mode") == mode:
            if _status_cache["data"] is None:
                raise unavailable()
            return _status_cache["data"]
        try:
            selected, values = await run_tools([
                ("get_supported_chains", {}),
                ("get_native_balance", {"address": ZERO, "tag": "latest"}),
            ])
            chainlist, balance = values
            chains = chainlist.get("result") if isinstance(chainlist, dict) else chainlist
            if not isinstance(chains, list) or not any(
                isinstance(c, dict) and str(c.get("chainid")) == str(CHAIN_ID) for c in chains
            ) or not isinstance(balance, str) or not re.fullmatch(r"[0-9]{1,78}", balance):
                raise unavailable()
            data = envelope(selected, connected=True, state="connected", sepolia_supported=True, live_balance_probe=True,
                            checked_at=int(time.time()), tools=sorted(TOOLS))
        except ProviderLimit as exc:
            return limited_status(mode, exc)
        except HTTPException as exc:
            if exc.status_code != 429:
                _status_cache.update(until=time.monotonic()+15, data=None, mode=mode)
            raise
        _status_cache.update(until=time.monotonic()+60, data=data, mode=mode)
        return data


# All data calls require an existing SIWE session. No tokens are forwarded upstream.
AuthHeader = Annotated[str | None, Header()]
Address = Annotated[str, Path(pattern=ADDRESS)]
TxHash = Annotated[str, Path(pattern=HASH)]
Page = Annotated[int, Query(ge=1, le=50)]
Limit = Annotated[int, Query(ge=1, le=25)]


@router.get("/balance/{address}")
async def balance(address: Address, authorization: AuthHeader = None):
    authenticated(authorization)
    return await query("get_native_balance", {"address": address, "tag": "latest"})


@router.get("/transactions/{address}")
async def transactions(address: Address, page: Page = 1, limit: Limit = 10, authorization: AuthHeader = None):
    authenticated(authorization)
    return await query("get_transactions", {"address": address, "page": page, "offset": limit, "sort": "desc"})


@router.get("/transfers/{address}")
async def transfers(address: Address, standard: Literal["erc20", "erc721", "erc1155"] = "erc20",
                    page: Page = 1, limit: Limit = 10, authorization: AuthHeader = None):
    authenticated(authorization)
    return await query("get_token_transfers", {"address": address, "standard": standard,
                     "page": page, "offset": limit, "sort": "desc"})


@router.get("/contracts/{address}/source")
async def source(address: Address, authorization: AuthHeader = None):
    authenticated(authorization)
    return await query("get_contract_source", {"address": address})


@router.get("/contracts/{address}/abi")
async def abi(address: Address, authorization: AuthHeader = None):
    authenticated(authorization)
    return await query("get_contract_abi", {"address": address})


@router.get("/transactions/status/{tx_hash}")
async def tx_status(tx_hash: TxHash, authorization: AuthHeader = None):
    authenticated(authorization)
    return await query("get_transaction_status", {"txhash": tx_hash})


@router.get("/logs/{address}")
async def logs(address: Address, start: Annotated[int, Query(ge=0, le=10**10)],
               end: Annotated[int, Query(ge=0, le=10**10)], limit: Limit = 10,
               authorization: AuthHeader = None):
    authenticated(authorization)
    if end < start or end - start > 5000:
        raise HTTPException(422, "Rango máximo de 5000 bloques")
    return await query("get_logs", {"address": address, "fromblock": start, "toblock": end,
                     "page": 1, "offset": limit})

# REST API V2 is separate from MCP. Explicit opt-in; no automatic paid fallback.
V2_URL = "https://api.etherscan.io/v2/api"

async def v2_block_number(client, key):
    # Fixed endpoint/action/chain; callers cannot override any query parameter.
    params = {"chainid": str(CHAIN_ID), "module": "proxy",
              "action": "eth_blockNumber", "apikey": key}
    try:
        async with client.stream("GET", V2_URL, params=params) as res:
            if res.status_code == 429:
                retry = res.headers.get("Retry-After", "")
                raise ProviderLimit(retry_after=int(retry) if retry.isascii() and retry.isdigit() and len(retry) <= 6 else None)
            res.raise_for_status()
            raw = bytearray()
            async for chunk in res.aiter_bytes():
                raw.extend(chunk)
                if len(raw) > MAX_BYTES:
                    raise ValueError("response too large")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("invalid response")
        result = data.get("result")
        if str(data.get("status")) == "0" and isinstance(result, str) and "rate limit" in result.lower():
            raise ProviderLimit()
        if ("error" in data or str(data.get("status")) == "0" or
            data.get("jsonrpc") != "2.0" or not isinstance(result, str) or
            not re.fullmatch(r"0x[0-9a-fA-F]{1,16}", result)):
            raise ValueError("invalid block")
        block = int(result, 16)
        if block <= 0:
            raise ValueError("invalid block")
        return block
    except (httpx.HTTPError, ValueError, TypeError, TimeoutError):
        # Never return the upstream body, request URL or API key.
        raise HTTPException(503, "Etherscan V2 no disponible o respuesta inválida") from None


@router.get("/v2/status")
async def v2_status(authorization: AuthHeader = None):
    authenticated(authorization)
    return await v2_probe()


async def v2_probe():
    """Internal probe; only call from a route with verified authentication."""
    if os.getenv("ETHERSCAN_V2_ENABLED", "false").lower() != "true":
        return {"provider": "etherscan-v2", "chain_id": CHAIN_ID, "network": "sepolia",
                "state": "disabled", "connected": False, "read_only": True}
    key = os.getenv("ETHERSCAN_API_KEY", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", key):
        raise HTTPException(503, "Etherscan V2 no configurado")
    async with _slot:
        limited = cooldown("rest-v2")
        if limited:
            raise limited
        await reserve()
        try:
            # V2 uses a query-string key: avoid logging request URLs.
            import logging
            logging.getLogger("httpx").setLevel(logging.WARNING)
            logging.getLogger("httpcore").setLevel(logging.WARNING)
            async with asyncio.timeout(10):
                async with httpx.AsyncClient(timeout=7, follow_redirects=False) as client:
                    block = await v2_block_number(client, key)
        except ProviderLimit as exc:
            _cooldown["rest-v2"] = (time.monotonic()+exc.wait, exc.scope)
            raise
        except TimeoutError:
            raise HTTPException(503, "Etherscan V2 no disponible") from None
    return {"provider": "etherscan-v2", "chain_id": CHAIN_ID, "network": "sepolia",
            "state": "connected", "connected": True, "read_only": True,
            "block_number": block, "checked_at": int(time.time())}
