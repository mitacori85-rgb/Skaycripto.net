"""Keyless SoChain read-only REST and MCP adapter; never signs or broadcasts."""
import asyncio
import json
import re
import time
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Header, HTTPException, Path
from app import authenticated

router = APIRouter(prefix="/beta/sochain", tags=["SoChain · solo lectura"])
REST = "https://sochain.com/api/v3/"
MCP = "https://sochain.com/mcp"
Network = Literal["BTC", "LTC", "DOGE", "ZEC", "BTCTEST", "LTCTEST", "DOGETEST", "ZECTEST"]
Transport = Literal["rest", "mcp"]
NETWORKS = ("BTC", "LTC", "DOGE", "ZEC", "BTCTEST", "LTCTEST", "DOGETEST", "ZECTEST")
TOOLS = {"network_info": "get_network_info", "balance": "get_balance",
         "block": "get_block", "transaction_status": "get_transaction_status"}
HASH = r"[0-9a-fA-F]{64}"
LIMIT = 512_000
_budget_lock = asyncio.Lock()
_cache_lock = asyncio.Lock()
_slot = asyncio.Semaphore(1)
_budget = {"minute": 0, "day": 0, "per_minute": 0, "per_day": 0}
_cache = {}

def unavailable():
    return HTTPException(503, "SoChain no disponible, respuesta inválida o límite del proveedor")

async def reserve(n):
    async with _budget_lock:
        minute, day = int(time.monotonic() // 60), int(time.time() // 86400)
        if _budget["minute"] != minute:
            _budget.update(minute=minute, per_minute=0)
        if _budget["day"] != day:
            _budget.update(day=day, per_day=0)
        if _budget["per_minute"] + n > 16 or _budget["per_day"] + n > 240:
            raise HTTPException(429, "Límite local de SoChain alcanzado", headers={"Retry-After": "60"})
        _budget["per_minute"] += n
        _budget["per_day"] += n

def checked(res):
    if res.status_code == 429:
        raise HTTPException(429, "Cuota gratuita del proveedor alcanzada", headers={"Retry-After": "60"})
    res.raise_for_status()

async def bounded(res):
    raw = bytearray()
    async for chunk in res.aiter_bytes():
        raw.extend(chunk)
        if len(raw) > LIMIT:
            raise ValueError("size")
    return json.loads(raw)

def matching(obj, ident):
    if not isinstance(obj, dict) or type(obj.get("id")) is not int or obj["id"] != ident:
        return None
    if obj.get("jsonrpc") != "2.0" or "error" in obj or not isinstance(obj.get("result"), dict):
        raise ValueError("rpc result")
    return obj["result"]

async def rpc_result(res, ident):
    media = res.headers.get("content-type", "").split(";")[0].strip().lower()
    if media == "application/json":
        result = matching(await bounded(res), ident)
        if result is not None:
            return result
    elif media == "text/event-stream":
        size, lines, pending = 0, [], b""
        async for chunk in res.aiter_bytes():
            size += len(chunk)
            if size > LIMIT:
                raise ValueError("size")
            pending += chunk
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                line = line.rstrip(b"\r")
                if not line and lines:
                    result = matching(json.loads(b"\n".join(lines)), ident)
                    lines = []
                    if result is not None:
                        return result
                elif line.startswith(b"data:"):
                    lines.append(line[5:].lstrip(b" "))
        if pending.startswith(b"data:"):
            lines.append(pending[5:].lstrip(b" "))
        if lines:
            result = matching(json.loads(b"\n".join(lines)), ident)
            if result is not None:
                return result
    raise ValueError("missing result")

class Client:
    def __init__(self, http):
        self.http = http
        self.headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        self.ident = 0

    async def send(self, method, params, notification=False):
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            self.ident += 1
            request["id"] = self.ident
        async with self.http.stream("POST", MCP, headers=self.headers, json=request) as res:
            checked(res)
            if method == "initialize":
                session = res.headers.get("Mcp-Session-Id")
                if session:
                    if not re.fullmatch(r"[!-~]{1,256}", session):
                        raise ValueError("session")
                    self.headers["Mcp-Session-Id"] = session
            if notification:
                if res.status_code not in (200, 202, 204):
                    raise ValueError("notification")
                return
            return await rpc_result(res, self.ident)

    async def query(self, operation, arguments):
        if operation not in TOOLS:
            raise ValueError("tool not allowed")
        try:
            init = await self.send("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                                    "clientInfo": {"name": "skaycripto-readonly", "version": "0.6.10"}})
            version = init.get("protocolVersion")
            if version not in ("2025-11-25", "2025-06-18", "2025-03-26"):
                raise ValueError("protocol")
            self.headers["MCP-Protocol-Version"] = version
            await self.send("notifications/initialized", {}, notification=True)
            result = await self.send("tools/call", {"name": TOOLS[operation], "arguments": arguments})
            if result.get("isError"):
                raise ValueError("tool")
            structured = result.get("structuredContent")
            if isinstance(structured, dict) and structured:
                return structured
            content = result.get("content")
            if not isinstance(content, list) or len(content) != 1 or content[0].get("type") != "text":
                raise ValueError("tool content")
            return json.loads(content[0]["text"])
        finally:
            if "Mcp-Session-Id" in self.headers:
                try:
                    async with self.http.stream("DELETE", MCP, headers=self.headers, timeout=2):
                        pass
                except httpx.HTTPError:
                    pass

def normalize(operation, raw, network=None, value=None):
    if not isinstance(raw, dict):
        raise ValueError("upstream object")
    if ("data" in raw or operation != "transaction_status") and "status" in raw and raw["status"] != "success":
        raise ValueError("upstream status")
    data = raw.get("data", raw)
    if not isinstance(data, dict) or not data:
        raise ValueError("upstream data")
    if operation == "network_info":
        height, block_hash = data.get("block_count"), data.get("best_block_hash")
        if type(height) is not int or height <= 0 or not isinstance(block_hash, str) or not re.fullmatch(HASH, block_hash):
            raise ValueError("network data")
        out = {"block_count": height, "best_block_hash": block_hash}
        pool = data.get("mempool")
        if isinstance(pool, dict) and type(pool.get("mempool_txs")) is int:
            out["mempool_txs"] = pool["mempool_txs"]
        return out
    if "network" in data and network is not None and data["network"] != network:
        raise ValueError("network mismatch")
    if operation == "balance":
        if not all(isinstance(data.get(k), str) and re.fullmatch(r"-?[0-9]{1,30}(?:\.[0-9]{1,8})?", data[k])
                   for k in ("confirmed", "unconfirmed")):
            raise ValueError("balance data")
    elif operation == "block":
        height, h = data.get("height"), data.get("hash")
        if type(height) is not int or height < 0 or not isinstance(h, str) or not re.fullmatch(HASH, h):
            raise ValueError("block data")
        if value is not None and (h.lower() != value.lower() if len(value) == 64 else height != int(value)):
            raise ValueError("block mismatch")
    elif operation == "transaction_status":
        h, status = data.get("hash"), data.get("status")
        if not isinstance(h, str) or not re.fullmatch(HASH, h) or (value is not None and h.lower() != value.lower()):
            raise ValueError("transaction mismatch")
        if not isinstance(status, str) or not re.fullmatch(r"[a-z_]{1,32}", status):
            raise ValueError("transaction status")
    # Only data from explicitly selected read tools; never execute upstream content.
    return data

async def read(transport, operation, network, value=None):
    if transport not in ("rest", "mcp") or operation not in TOOLS or network not in NETWORKS:
        raise HTTPException(422, "Consulta no permitida")
    await reserve(4 if transport == "mcp" else 1)
    arguments = {"network": network}
    if value is not None:
        arguments[{"balance": "address", "block": "block", "transaction_status": "hash"}[operation]] = value
    try:
        async with asyncio.timeout(20):
            async with _slot:
                async with httpx.AsyncClient(timeout=7, follow_redirects=False) as http:
                    if transport == "rest":
                        path = operation + "/" + network + ("/" + value if value is not None else "")
                        async with http.stream("GET", REST + path, headers={"Accept": "application/json"}) as res:
                            checked(res)
                            raw = await bounded(res)
                    else:
                        raw = await Client(http).query(operation, arguments)
                    data = normalize(operation, raw, network, value)
        return {"provider": "SoChain", "transport": transport, "network": network,
                "connected": True, "read_only": True, "mode": "keyless",
                "checked_at": int(time.time()), "data": data}
    except (TimeoutError, httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
        raise unavailable() from None

@router.get("/networks")
def networks():
    return {"provider": "SoChain", "networks": NETWORKS, "default": "BTCTEST", "read_only": True,
            "mode": "keyless", "ethereum": "separate-sepolia", "local_request_limit_per_day": 240,
            "quota_scope": "single process; resets on restart", "tools": sorted(TOOLS.values())}

@router.get("/{transport}/network/{network}")
async def network_info(transport: Transport, network: Network):
    key = (transport, network)
    async with _cache_lock:
        item = _cache.get(key)
        if item and item[0] > time.monotonic():
            return item[1]
        data = await read(transport, "network_info", network)
        _cache[key] = (time.monotonic() + 60, data)
        return data

BASE58 = "[1-9A-HJ-NP-Za-km-z]"
PREFIX = {"BTC": "[13]", "BTCTEST": "[mn2]", "LTC": "[LM3]", "LTCTEST": "[mnQ2]",
          "DOGE": "[DA9]", "DOGETEST": "[n2]", "ZEC": "t[13]", "ZECTEST": "t[m2]"}
BECH32 = {"BTC": "bc1", "BTCTEST": "tb1", "LTC": "ltc1", "LTCTEST": "tltc1"}
def valid_address(network, address):
    if network.startswith("ZEC"):
        return re.fullmatch(PREFIX[network] + BASE58 + "{33}", address) is not None
    if re.fullmatch(PREFIX[network] + BASE58 + "{25,34}", address):
        return True
    prefix = BECH32.get(network)
    return bool(prefix and re.fullmatch(prefix + "[qp][023456789acdefghjklmnpqrstuvwxyz]{11,86}", address)
                and len(address) <= 90)

AuthHeader = Annotated[str | None, Header()]
Value = Annotated[str, Path(min_length=1, max_length=90)]

@router.get("/{transport}/balance/{network}/{address}")
async def balance(transport: Transport, network: Network, address: Value, authorization: AuthHeader = None):
    authenticated(authorization)
    if not valid_address(network, address):
        raise HTTPException(422, "Dirección pública incompatible con la red")
    return await read(transport, "balance", network, address)

@router.get("/{transport}/block/{network}/{block}")
async def block_info(transport: Transport, network: Network, block: Value, authorization: AuthHeader = None):
    authenticated(authorization)
    if not re.fullmatch(r"[0-9]{1,10}|" + HASH, block):
        raise HTTPException(422, "Altura o hash de bloque inválido")
    return await read(transport, "block", network, block)

@router.get("/{transport}/transaction/{network}/{tx_hash}")
async def transaction(transport: Transport, network: Network, tx_hash: Value, authorization: AuthHeader = None):
    authenticated(authorization)
    if not re.fullmatch(HASH, tx_hash):
        raise HTTPException(422, "Hash de transacción inválido")
    return await read(transport, "transaction_status", network, tx_hash)
