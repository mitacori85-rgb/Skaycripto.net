"""Beta pública de pruebas. Reutiliza SIWE, RPC y Quantum Shield del repositorio."""
import asyncio
import os
import httpx
import time
from pathlib import Path
from threading import Lock

from fastapi import HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from app import app, root, sepolia_status
import web3_read  # registers read-only Sepolia routes on the reused app
from etherscan_mcp import router as etherscan_router, v2_probe
from beta_personal import router as personal_router, configured_owner
from service_auth import service_router, skayscan_router, token_active
from workers_ai import router as workers_ai_router
from claude_gateway import router as claude_router
from sochain_read import router as sochain_router
from x402_sim import router as x402_router
from bounty import router as bounty_router
from api.shield import DemoAccount, DemoSigner, Transfer, Authorization, Rejected

ROOT = Path(__file__).parent
app.title = "Skaycripto Beta"
app.version = "0.6.10-beta"
app.include_router(etherscan_router)
app.include_router(personal_router)
app.include_router(workers_ai_router)
app.include_router(claude_router)
app.include_router(sochain_router)
app.include_router(x402_router)
app.include_router(bounty_router)
app.router.routes[:] = [r for r in app.router.routes if getattr(r, "endpoint", None) not in (root, sepolia_status)]

# Process-wide bounded gates for the single-worker staging deployment.
class Guard:
    """One shared 30/minute Web3 budget across legacy and Beta routes."""
    def __init__(self, app):
        self.app = app
        self.lock = Lock()
        self.start = time.monotonic()
        self.count = 0
        self.read_start = time.monotonic()
        self.read_count = 0
        self.x402_start = time.monotonic()
        self.x402_count = 0
        self.bounty_start = time.monotonic()
        self.bounty_count = 0
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if scope["path"].startswith("/auth/") or scope["path"] == "/beta/shield":
            with self.lock:
                now = time.monotonic()
                if now - self.start >= 60:
                    self.start, self.count = now, 0
                self.count += 1
                blocked = self.count > 120
            if blocked:
                return await JSONResponse({"detail":"Intenta nuevamente en un minuto"},429,headers={"Cache-Control":"no-store","Retry-After":"60"})(scope,receive,send)
        if scope["path"].startswith("/beta/x402/") and scope["method"] == "POST":
            with self.lock:
                now = time.monotonic()
                if now - self.x402_start >= 60:
                    self.x402_start, self.x402_count = now, 0
                self.x402_count += 1
                blocked = self.x402_count > 60
            if blocked:
                return await JSONResponse({"detail":"Límite de simulaciones de prueba"},429,headers={"Cache-Control":"no-store","Retry-After":"60"})(scope,receive,send)
        if scope["path"].startswith("/beta/bounty/"):
            with self.lock:
                now = time.monotonic()
                if now - self.bounty_start >= 60:
                    self.bounty_start, self.bounty_count = now, 0
                self.bounty_count += 1
                blocked = self.bounty_count > 90
            if blocked:
                return await JSONResponse({"detail":"Límite de solicitudes de Bounty"},429,headers={"Cache-Control":"no-store","Retry-After":"60"})(scope,receive,send)
        if scope["path"].startswith(("/beta/web3/", "/v1/")):
            with self.lock:
                now = time.monotonic()
                if now - self.read_start >= 60:
                    self.read_start, self.read_count = now, 0
                self.read_count += 1
                blocked = self.read_count > 30
            if blocked:
                return await JSONResponse({"detail":"Límite de consultas de prueba"},429,headers={"Cache-Control":"no-store","Retry-After":"60"})(scope,receive,send)
        if scope["method"] == "POST":
            body = bytearray()
            while True:
                event = await receive()
                if event["type"] == "http.disconnect":
                    return
                body.extend(event.get("body", b""))
                if len(body) > 8192:
                    return await JSONResponse({"detail":"Solicitud demasiado grande"},413,headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})(scope,receive,send)
                if not event.get("more_body", False):
                    break
            original = receive
            done = False
            async def replay():
                nonlocal done
                if not done:
                    done = True
                    return {"type":"http.request","body":bytes(body),"more_body":False}
                return await original()
            receive = replay
        await self.app(scope, receive, send)

app.add_middleware(Guard)
@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail":"Solicitud inválida"}, status_code=422)

@app.get("/", include_in_schema=False)
def landing():
    return FileResponse(ROOT/"beta.html",headers={
        "Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        "X-Frame-Options":"DENY","Referrer-Policy":"no-referrer"})
@app.get("/beta.css", include_in_schema=False)
def stylesheet(): return FileResponse(ROOT/"beta.css", media_type="text/css")
@app.get("/beta.js", include_in_schema=False)
def javascript(): return FileResponse(ROOT/"beta.js", media_type="application/javascript")

# Public compiled artifacts only. The browser wallet, never this API,
# decides whether to sign and broadcast a Sepolia contract creation.
PUBLIC = ROOT/"api"/"public"
TOKENS_CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"

@app.get("/tokens", include_in_schema=False)
def tokens_page():
    return FileResponse(PUBLIC/"tokens.html", headers={"Content-Security-Policy":TOKENS_CSP})

@app.get("/public/tokens.js", include_in_schema=False)
def tokens_script():
    return FileResponse(PUBLIC/"tokens.js", media_type="application/javascript")

@app.get("/public/sky-artifact.json", include_in_schema=False)
def sky_artifact():
    return FileResponse(PUBLIC/"sky-artifact.json", media_type="application/json")

@app.get("/public/genesis-artifact.json", include_in_schema=False)
def genesis_artifact():
    return FileResponse(PUBLIC/"genesis-artifact.json", media_type="application/json")

@app.get("/public/genesis.svg", include_in_schema=False)
def genesis_art():
    return FileResponse(PUBLIC/"genesis.svg", media_type="image/svg+xml",
                        headers={"Content-Security-Policy":"default-src 'none'; sandbox"})

cache = {"until":0, "data":None}
rpc_lock = asyncio.Lock()
@app.get("/sepolia/status")
async def cached_status():
    async with rpc_lock:
        if cache["until"]>time.monotonic():
            if cache["data"] is None: raise HTTPException(503,"Sepolia no disponible")
            return cache["data"]
        try:
            # Reuse strict, size-bounded, timeout-bounded, chain-validated RPC.
            block = web3_read.quantity(await web3_read.read("eth_blockNumber", []))
            if block <= 0:
                raise HTTPException(503, "Bloque inválido")
            data = {"connected": True, "chain_id": web3_read.CHAIN_ID, "read_only": True,
                    "block_number": block, "network": "sepolia",
                    "checked_at": int(time.time())}
        except HTTPException:
            cache.update(until=time.monotonic()+10,data=None)
            raise HTTPException(503, "Sepolia no disponible") from None
        cache.update(until=time.monotonic()+30,data=data)
        return data

@app.get("/v1/network", tags=["Sepolia pública"])
async def v1_network():
    return await cached_status()


@app.get("/v1/public/status", tags=["Sepolia pública"])
async def legacy_public_status():
    # Compatibility for old links and monitors; still shares the strict RPC cache.
    data = await cached_status()
    return {**data, "api":"online", "mode":"test", "version":app.version,
            "network":"Ethereum Sepolia", "siwe":"eip-4361-eoa",
            "quantum_shield":"experimental-off-chain"}

# All numbers are deliberately fictitious, not investment recommendations or market quotes.
COLLECTIONS = [
    {"id":"crypto","label":"Cripto","assets":[{"symbol":"BTC","name":"Bitcoin","price":65000,"change":1.4},{"symbol":"ETH","name":"Ethereum","price":3200,"change":-0.8},{"symbol":"SOL","name":"Solana","price":150,"change":2.1}]},
    {"id":"equity","label":"Acciones","assets":[{"symbol":"AAPL","name":"Apple","price":190,"change":0.5},{"symbol":"MSFT","name":"Microsoft","price":420,"change":-0.3},{"symbol":"NVDA","name":"NVIDIA","price":120,"change":1.8}]},
    {"id":"etf","label":"ETF","assets":[{"symbol":"SPY","name":"S&P 500 ETF","price":520,"change":0.7},{"symbol":"QQQ","name":"Nasdaq 100 ETF","price":440,"change":0.9}]},
    {"id":"fx","label":"Divisas","assets":[{"symbol":"USD/MXN","name":"Dólar / peso","price":18.5,"change":-0.2},{"symbol":"EUR/USD","name":"Euro / dólar","price":1.08,"change":0.1}]}
]
@app.get("/beta/collections")
def collections():
    return {"mode":"simulation","currency":"indicative demo units","market_data":False,"collections":COLLECTIONS}

@app.get("/beta/shield")
def shield_status():
    # Isolated, ephemeral keys and fictional local ledger. Never sends a transaction.
    signer = DemoSigner()
    acct = bytes.fromhex("11"*20)
    demo = DemoAccount(chain_id=11155111, account=acct, initial_balance=100,
        classic_key=signer.classic.public_key(), pq_key=signer.pq.public_key())
    op = Transfer(11155111,acct,bytes.fromhex("22"*20),1,0,int(time.time())+60)
    auth = signer.sign(op)
    bad = Authorization(auth.classic,bytes([auth.post_quantum[0]^1])+auth.post_quantum[1:])
    tamper=False
    try: demo.execute(op,bad)
    except Rejected: tamper=demo.balance==100 and demo.nonce==0
    demo.execute(op,auth)
    valid=demo.balance==99 and demo.nonce==1
    replay=False
    try: demo.execute(op,auth)
    except Rejected: replay=demo.balance==99 and demo.nonce==1
    return {"mode":"experimental-off-chain","algorithms":["ECDSA-secp256k1","ML-DSA-65"],
            "valid":valid,"tamper_rejected":tamper,"replay_rejected":replay,
            "broadcast":False,"real_funds":False}



# Static service token grants only these explicit read routes; never establishes
# a SIWE wallet session, invokes AI, signs, or broadcasts.
async def service_wallet():
    address = configured_owner()
    if address is None:
        raise HTTPException(503, "Cartera de consulta Sepolia no configurada")
    return await web3_read.public_address(address)

app.include_router(service_router(cached_status, service_wallet, collections))
app.include_router(skayscan_router(cached_status, shield_status, v2_probe))

@app.on_event("startup")
async def service_bearer_startup_check():
    token = os.getenv("SKAYCRIPTO_API_TOKEN", "")
    if not token or not token_active():
        # Expiry disables private service routes without taking down public health/Sepolia.
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://internal") as client:
            response = await client.get("/v1/service/status",
                                        headers={"Authorization": "Bearer " + token})
            if response.status_code != 401:
                raise RuntimeError("Inactive service credential accepted")
        print("SKAY_BEARER INACTIVE: credential missing, expired or improperly configured; private routes denied", flush=True)
        return
    # In-process HTTP checks, no upstream calls and no credential output.
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://internal") as client:
            valid = {"Authorization": "Bearer " + token}
            wrong = {"Authorization": "Bearer invalid"}
            checks = (
                (await client.get("/v1/service/status", headers=valid)).status_code == 200,
                (await client.get("/v1/service/status")).status_code == 401,
                (await client.get("/v1/service/status", headers=wrong)).status_code == 401,
                (await client.post("/v1/service/status", headers=valid)).status_code == 405,
                (await client.get("/auth/me", headers=valid)).status_code == 401,
                (await client.get("/v1/service/collections", headers=valid)).json().get("market_data") is False,
            )
            if not all(checks):
                raise RuntimeError("Service Bearer startup check failed")
    except Exception:
        raise RuntimeError("Service Bearer startup check failed") from None
    print("SKAY_BEARER PASS: correct credential accepted; missing/invalid rejected; writes and SIWE denied; collections simulated; expiration enforced", flush=True)

