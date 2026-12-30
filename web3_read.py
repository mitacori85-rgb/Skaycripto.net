"""Bounded read-only Sepolia API. No transaction signing, broadcast or custody."""
import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Annotated

import httpx
from eth_utils import keccak, to_checksum_address
from fastapi import Header, HTTPException, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from app import app, authenticated, CHAIN_ID, RPC_URL

ADDRESS = r"^0x[0-9a-fA-F]{40}$"
HASH = r"^0x[0-9a-fA-F]{64}$"
MAX_RPC_BYTES = 2_000_000
READ_METHODS = frozenset({
    "eth_chainId", "eth_blockNumber", "eth_getBalance", "eth_getTransactionCount",
    "eth_getBlockByNumber", "eth_getTransactionReceipt", "eth_getCode", "eth_call", "eth_gasPrice",
})
_rpc_slots = asyncio.Semaphore(4)


def upstream_error():
    return HTTPException(502, "Respuesta del nodo de pruebas inválida o no disponible")


def quantity(value):
    if not isinstance(value, str) or not re.fullmatch(r"0x(?:0|[1-9a-fA-F][0-9a-fA-F]{0,63})", value):
        raise upstream_error()
    return int(value, 16)


def hash_value(value):
    if not isinstance(value, str) or not re.fullmatch(HASH, value):
        raise upstream_error()
    return value.lower()


def address_value(value):
    if not isinstance(value, str) or not re.fullmatch(ADDRESS, value):
        raise upstream_error()
    return to_checksum_address(value)


async def rpc(client, method, params):
    if method not in READ_METHODS:
        raise RuntimeError("Forbidden RPC method")
    try:
        async with client.stream("POST", RPC_URL, json={
            "jsonrpc": "2.0", "id": 1, "method": method, "params": params
        }) as response:
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > MAX_RPC_BYTES:
                    raise ValueError("oversize")
        payload = json.loads(data)
        if (not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0"
                or type(payload.get("id")) is not int or payload["id"] != 1
                or "error" in payload or "result" not in payload):
            raise ValueError("invalid RPC result")
        return payload["result"]
    except (httpx.HTTPError, ValueError, TypeError, UnicodeError):
        raise upstream_error() from None


async def read(method, params):
    """Verify chain on every bounded operation; no raw user-selected RPC methods."""
    try:
        async with asyncio.timeout(20):
            async with _rpc_slots:
                async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
                    if quantity(await rpc(client, "eth_chainId", [])) != CHAIN_ID:
                        raise HTTPException(503, "Nodo distinto de Sepolia")
                    return await rpc(client, method, params)
    except TimeoutError:
        raise HTTPException(503, "Tiempo de espera del nodo agotado") from None


def envelope(**fields):
    return {"network": "sepolia", "chain_id": CHAIN_ID, "read_only": True, **fields}


@app.get("/beta/web3/wallet")
async def wallet(authorization: Annotated[str | None, Header()] = None):
    _, address = authenticated(authorization)
    balance = quantity(await read("eth_getBalance", [address, "latest"]))
    nonce = quantity(await read("eth_getTransactionCount", [address, "latest"]))
    return envelope(address=address, balance_wei=str(balance), transaction_count=str(nonce))


@app.get("/beta/web3/blocks/{number}")
async def block(number: Annotated[str, Path(pattern=r"^(latest|0|[1-9][0-9]{0,15})$")]):
    tag = number if number == "latest" else hex(int(number))
    result = await read("eth_getBlockByNumber", [tag, False])
    if result is None:
        raise HTTPException(404, "Bloque no encontrado")
    if not isinstance(result, dict) or not isinstance(result.get("transactions"), list):
        raise upstream_error()
    n = quantity(result.get("number"))
    if number != "latest" and n != int(number):
        raise upstream_error()
    txs = result["transactions"]
    return envelope(block_number=n, block_hash=hash_value(result.get("hash")),
                    timestamp=quantity(result.get("timestamp")),
                    transaction_count=len(txs), transaction_hashes=[hash_value(h) for h in txs[:10]],
                    gas_used=str(quantity(result.get("gasUsed"))))


@app.get("/beta/web3/transactions/{tx_hash}")
async def transaction(tx_hash: Annotated[str, Path(pattern=HASH)]):
    result = await read("eth_getTransactionReceipt", [tx_hash])
    if result is None:
        raise HTTPException(404, "Recibo no encontrado o aún pendiente")
    if not isinstance(result, dict) or hash_value(result.get("transactionHash")) != tx_hash.lower():
        raise upstream_error()
    status = quantity(result.get("status"))
    if status not in (0, 1):
        raise upstream_error()
    return envelope(transaction_hash=tx_hash.lower(), block_number=quantity(result.get("blockNumber")),
                    sender=address_value(result.get("from")),
                    recipient=address_value(result["to"]) if result.get("to") is not None else None,
                    evm_success=status == 1, gas_used=str(quantity(result.get("gasUsed"))))


@app.get("/beta/web3/contracts/{address}")
async def contract(address: Annotated[str, Path(pattern=ADDRESS)]):
    addr = to_checksum_address(address)
    result = await read("eth_getCode", [addr, "latest"])
    if not isinstance(result, str) or not re.fullmatch(r"0x(?:[0-9a-fA-F]{2})*", result):
        raise upstream_error()
    return envelope(address=addr, bytecode_present=len(result)>2, bytecode_bytes=(len(result)-2)//2,
                    audited=False)


@app.get("/beta/web3/tokens/{contract_address}")
async def token_balance(contract_address: Annotated[str, Path(pattern=ADDRESS)],
                        standard: Annotated[str, Query(pattern=r"^(erc20|erc721|erc1155)$")] = "erc20",
                        token_id: Annotated[str | None, Query(pattern=r"^(0|[1-9][0-9]{0,77})$")] = None,
                        authorization: Annotated[str | None, Header()] = None):
    _, owner = authenticated(authorization)
    args = owner[2:].lower().zfill(64)
    if standard == "erc1155":
        if token_id is None or int(token_id) >= 2**256:
            raise HTTPException(422, "Token ID uint256 requerido")
        args += format(int(token_id), "064x")
        signature = "balanceOf(address,uint256)"
    else:
        if token_id is not None:
            raise HTTPException(422, "Token ID solo aplica a ERC-1155")
        signature = "balanceOf(address)"
    data = "0x" + keccak(text=signature)[:4].hex() + args
    addr = to_checksum_address(contract_address)
    result = await read("eth_call", [{"to": addr, "data": data, "gas": "0x186a0"}, "latest"])
    if not isinstance(result, str) or not re.fullmatch(r"0x[0-9a-fA-F]{64}", result):
        raise HTTPException(422, "Contrato sin retorno balanceOf compatible")
    return envelope(contract=addr, owner=owner, requested_standard=standard, token_id=token_id,
                    balance_base_units=str(int(result, 16)), standard_certified=False)


# Consolidated from the earlier beta-sepolia-endpoints branch. All aliases use
# the same strict RPC client, chain verification and shared process gate.
def format_units(value, decimals):
    whole, fraction = divmod(value, 10 ** decimals)
    return f"{whole}.{fraction:0{decimals}d}".rstrip("0").rstrip(".") if fraction else str(whole)


@app.get("/v1/gas", tags=["Sepolia pública"])
@app.get("/beta/web3/gas", tags=["Sepolia pública"])
async def gas_price():
    price = quantity(await read("eth_gasPrice", []))
    return envelope(gas_price_wei=str(price), gas_price_gwei=format_units(price, 9),
                    estimate_only=True)


@app.get("/v1/wallet/{address}", tags=["Sepolia pública"])
@app.get("/beta/web3/addresses/{address}", tags=["Sepolia pública"])
async def public_address(address: Annotated[str, Path(pattern=ADDRESS)]):
    addr = to_checksum_address(address)
    amount = quantity(await read("eth_getBalance", [addr, "latest"]))
    return envelope(address=addr, balance_wei=str(amount),
                    balance_test_eth=format_units(amount, 18),
                    address_public=True, ownership_verified=False)


@app.get("/v1/blocks/latest", tags=["Sepolia pública"])
async def v1_latest_block():
    result = await block("latest")
    try:
        timestamp = datetime.fromtimestamp(result["timestamp"], timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        raise upstream_error() from None
    return {**result, "timestamp_unix": result["timestamp"], "timestamp": timestamp}


@app.get("/v1/transactions/{tx_hash}", tags=["Sepolia pública"])
async def v1_receipt(tx_hash: Annotated[str, Path(pattern=HASH)]):
    return await transaction(tx_hash)


# Public JSON-RPC adapter. It shares Beta's /beta/web3/ rate gate, body cap,
# upstream semaphore, timeout and chain validation. No arbitrary forwarding.
_RPC_PATH = "/beta/web3/rpc"
_RPC_HEADERS = {"Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"}
_RPC_ZERO_PARAMS = frozenset({"eth_chainId", "eth_blockNumber", "eth_gasPrice", "net_version"})
_RPC_ADDR_PARAMS = frozenset({"eth_getBalance", "eth_getTransactionCount", "eth_getCode"})
_RPC_BLOCK_TAG = re.compile(r"^(?:latest|pending|earliest|safe|finalized|0x(?:0|[1-9a-fA-F][0-9a-fA-F]{0,15}))$")


def _rpc_params_ok(method, params):
    if not isinstance(params, list):
        return False
    if method in _RPC_ZERO_PARAMS:
        return not params
    if method in _RPC_ADDR_PARAMS:
        return (len(params) == 2 and isinstance(params[0], str)
                and re.fullmatch(ADDRESS, params[0]) is not None
                and isinstance(params[1], str) and _RPC_BLOCK_TAG.fullmatch(params[1]) is not None)
    if method == "eth_getTransactionReceipt":
        return len(params) == 1 and isinstance(params[0], str) and re.fullmatch(HASH, params[0]) is not None
    if method == "eth_getBlockByNumber":
        return (len(params) == 2 and isinstance(params[0], str)
                and _RPC_BLOCK_TAG.fullmatch(params[0]) is not None and params[1] is False)
    return False


def _rpc_reply(request_id, *, result=None, error=None, status=200):
    body = {"jsonrpc": "2.0", "id": request_id}
    if error is None:
        body["result"] = result
    else:
        body["error"] = {"code": error[0], "message": error[1]}
    return JSONResponse(body, status_code=status, headers=_RPC_HEADERS)


@app.options(_RPC_PATH, include_in_schema=False)
def rpc_preflight():
    return Response(status_code=204, headers={
        **_RPC_HEADERS, "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "600",
    })


@app.post(_RPC_PATH, tags=["Sepolia JSON-RPC"])
async def public_json_rpc(request: Request):
    """Single-request, read-only JSON-RPC 2.0. No signing or broadcasting."""
    request_id = None
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        return _rpc_reply(None, error=(-32600, "JSON content type required"), status=415)
    try:
        body = await request.json()
    except (ValueError, UnicodeError, RecursionError):
        return _rpc_reply(None, error=(-32700, "Parse error"))
    if not isinstance(body, dict):
        return _rpc_reply(None, error=(-32600, "Single JSON-RPC request required"))
    supplied_id = body.get("id")
    if type(supplied_id) is int and -(2**53-1) <= supplied_id <= 2**53-1:
        request_id = supplied_id
    elif isinstance(supplied_id, str) and 0 < len(supplied_id) <= 128:
        request_id = supplied_id
    method = body.get("method")
    if (request_id is None or body.get("jsonrpc") != "2.0" or not isinstance(method, str)
            or len(method) > 64 or set(body) - {"jsonrpc", "id", "method", "params"}):
        return _rpc_reply(None, error=(-32600, "Invalid request"))
    allowed = _RPC_ZERO_PARAMS | _RPC_ADDR_PARAMS | {"eth_getTransactionReceipt", "eth_getBlockByNumber"}
    if method not in allowed:
        return _rpc_reply(request_id, error=(-32601, "Method not available on read-only Sepolia RPC"))
    params = body.get("params", [])
    if not _rpc_params_ok(method, params):
        return _rpc_reply(request_id, error=(-32602, "Invalid params"))
    try:
        # read() checks the live upstream chain on every request. net_version
        # maps to a verified chain ID rather than relying on provider support.
        if method in {"eth_chainId", "net_version"}:
            chain = quantity(await read("eth_chainId", []))
            if chain != CHAIN_ID:
                raise upstream_error()
            result = hex(chain) if method == "eth_chainId" else str(chain)
        else:
            result = await read(method, params)
        return _rpc_reply(request_id, result=result)
    except HTTPException:
        return _rpc_reply(request_id, error=(-32000, "Sepolia upstream unavailable"))
