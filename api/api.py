"""Skaycripto API — read-only test and cryptographic verification service."""
import hashlib
import hmac
import json
import os
import time
import re
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec,mldsa
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated
from shield import Transfer, Rejected

ROOT=Path(__file__).resolve().parent
VERSION="0.5.0"
HEADER=APIKeyHeader(name="X-API-Key",auto_error=False)
TEST_CHAINS={1337,31337,11155111}
MAX_BODY=20000
HexAddress=Annotated[str,Field(pattern=r"^0x[0-9a-fA-F]{40}$",min_length=42,max_length=42)]

class VerifyRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    chain_id:int=Field(gt=0,le=2**32-1)
    account:HexAddress
    recipient:HexAddress
    amount_wei:Annotated[str,Field(pattern=r"^[1-9][0-9]{0,77}$",max_length=78)]
    nonce:int=Field(ge=0,le=2**64-1)
    deadline:int=Field(ge=0,le=2**64-1)
    signature_classic:Annotated[str,Field(pattern=r"^0x(?:[a-fA-F0-9]{2}){8,72}$",min_length=18,max_length=146)]
    signature_pq:Annotated[str,Field(pattern=r"^0x[0-9a-fA-F]{6618}$",min_length=6620,max_length=6620)]

def fromhex(x):
    if not isinstance(x,str) or not re.fullmatch(r"0x(?:[0-9a-fA-F]{2})+",x):
        raise ValueError("Hexadecimal inválido")
    return bytes.fromhex(x[2:])

class RequestGuard:
    """Bound request body before FastAPI parses it, including chunked HTTP."""
    def __init__(self, app): self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http": return await self.app(scope,receive,send)
        async def guarded_send(event):
            if event["type"]=="http.response.start":
                headers=event.setdefault("headers",[])
                headers.extend([(b"cache-control",b"no-store"),(b"x-content-type-options",b"nosniff"),(b"x-frame-options",b"DENY")])
            await send(event)
        if scope["method"]=="POST":
            headers=dict(scope.get("headers",[]))
            if headers.get(b"content-type",b"").split(b";",1)[0].strip().lower()!=b"application/json":
                return await JSONResponse({"detail":"Se requiere application/json"},415)(scope,receive,guarded_send)
            lengths=[v for k,v in scope.get("headers",[]) if k==b"content-length"]
            if lengths:
                if len(lengths)!=1 or not re.fullmatch(rb"[0-9]{1,10}",lengths[0]):
                    return await JSONResponse({"detail":"Content-Length inválido"},400)(scope,receive,guarded_send)
                if int(lengths[0])>MAX_BODY:
                    return await JSONResponse({"detail":"Solicitud demasiado grande"},413)(scope,receive,guarded_send)
            body=bytearray()
            while True:
                event=await receive()
                if event["type"]=="http.disconnect":return
                body.extend(event.get("body",b""))
                if len(body)>MAX_BODY:
                    return await JSONResponse({"detail":"Solicitud demasiado grande"},413)(scope,receive,guarded_send)
                if not event.get("more_body",False):break
            if lengths and len(body)!=int(lengths[0]):
                return await JSONResponse({"detail":"Content-Length no coincide"},400)(scope,receive,guarded_send)
            delivered=False
            original=receive
            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered=True
                    return {"type":"http.request","body":bytes(body),"more_body":False}
                return await original()
            receive=replay
        return await self.app(scope,receive,guarded_send)

class RateGate:
    """Simple process-wide fixed-window cap; no per-IP unbounded map."""
    def __init__(self,limit,period=60):self.limit=limit;self.period=period;self.start=time.monotonic();self.count=0;self.lock=Lock()
    def check(self):
        with self.lock:
            now=time.monotonic()
            if now-self.start>=self.period:self.start=now;self.count=0
            if self.count>=self.limit:
                raise HTTPException(429,"Límite de solicitudes de laboratorio",headers={"Retry-After":str(max(1,int(self.period-(now-self.start))+1))})
            self.count+=1

class RPC:
    """Only configured read-only methods. No arbitrary RPC proxy."""
    ALLOWED={"eth_chainId","eth_blockNumber","eth_getTransactionReceipt","eth_getBalance","eth_getTransactionCount"}
    def __init__(self,url,transport=None):
        u=urlsplit(url)
        if u.scheme not in {"https","http"} or not u.hostname or u.username or u.password or u.fragment:
            raise ValueError("RPC URL inválida")
        if u.scheme=="http" and u.hostname not in {"127.0.0.1","localhost","::1"}:
            raise ValueError("RPC remota requiere HTTPS")
        self.url=url
        self.transport=transport
    def call(self,method,params):
        if method not in self.ALLOWED:
            raise ValueError("Método no autorizado")
        try:
            with httpx.Client(timeout=5,follow_redirects=False,trust_env=False,transport=self.transport) as client:
                with client.stream("POST",self.url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params}) as r:
                    r.raise_for_status()
                    data=bytearray()
                    for chunk in r.iter_bytes():
                        data.extend(chunk)
                        if len(data)>2_000_000: raise ValueError("RPC response too large")
            result=json.loads(data)
            if not isinstance(result,dict) or result.get("jsonrpc")!="2.0" or type(result.get("id")) is not int or result.get("id")!=1 or "error" in result or "result" not in result:
                raise ValueError("Invalid RPC response")
            return result["result"]
        except (httpx.HTTPError,ValueError,TypeError) as e:
            # Do not expose credentials embedded in the RPC URL.
            raise HTTPException(502,"Nodo de pruebas no disponible o respuesta inválida") from None
    @staticmethod
    def quantity(value):
        if not isinstance(value,str) or not re.fullmatch(r"0x[0-9a-fA-F]+",value) or len(value)>66:
            raise HTTPException(502,"Dato del nodo inválido")
        return int(value,16)
    def validate_chain(self,chain):
        actual=self.quantity(self.call("eth_chainId",[]))
        if actual!=chain or actual not in TEST_CHAINS:
            raise HTTPException(409,"Red RPC distinta de la red de pruebas configurada")
        return actual

def create_app(config_path=None,rpc=None,rate_limit=120):
    env_config=os.environ.get("SKAY_CONFIG_JSON") if config_path is None else None
    if env_config:
        if len(env_config)>20000:raise ValueError("Configuración demasiado grande")
        config=json.loads(env_config)
    else:
        filename=Path(config_path or os.environ.get("SKAY_CONFIG",ROOT/"config/config.json"))
        if filename.stat().st_size>20000:raise ValueError("Configuración demasiado grande")
        config=json.loads(filename.read_text())
    watch=config.get("watch_address")
    if watch is not None and (not isinstance(watch,str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}",watch) or int(watch,16)==0):
        raise ValueError("Dirección pública de consulta inválida")
    key_hash=config["api_key_sha256"]
    if not isinstance(key_hash,str) or not re.fullmatch("[a-f0-9]{64}",key_hash):
        raise ValueError("Hash de clave API inválido")
    chain=config["chain_id"]
    if type(chain) is not int or chain not in TEST_CHAINS: raise ValueError("Red de prueba requerida")
    account=fromhex(config["account"])
    if len(account)!=20 or account==bytes(20): raise ValueError("Cuenta de prueba inválida")
    classic=ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256K1(),fromhex(config["classic_public_key"]))
    pq=mldsa.MLDSA65PublicKey.from_public_bytes(fromhex(config["pq_public_key"]))
    if rpc is None and os.environ.get("SKAY_RPC_URL"):
        rpc=RPC(os.environ["SKAY_RPC_URL"])
    show_docs=os.environ.get("SKAY_DOCS","1")=="1"
    app=FastAPI(title="Skaycripto Quantum Shield — API experimental",version=VERSION,
        docs_url="/docs" if show_docs else None,redoc_url="/redoc" if show_docs else None,openapi_url="/openapi.json" if show_docs else None,
        description="Verificación criptográfica local y consultas de solo lectura a una red de pruebas. No firma ni transmite transacciones.")
    accepted_gate=RateGate(rate_limit); rejected_gate=RateGate(60)
    from siwe_auth import install_siwe
    lookup_session = install_siwe(app, os.getenv("SKAY_SIWE_ORIGIN", "https://skaycripto-api-staging.up.railway.app"), RateGate(60))
    personal_paths = frozenset({"/v1/status","/v1/network","/v1/sepolia/status","/v1/wallet"})
    def authenticate(request:Request,key:Annotated[str|None,Depends(HEADER)]):
        if key and len(key)<=200 and hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(),key_hash):
            accepted_gate.check()
            return
        # A SIWE bearer is not a general API key. Only the privately configured
        # watch wallet, on Sepolia, may use it for these exact GET endpoints.
        if watch and chain==11155111 and request.method=="GET" and request.url.path in personal_paths:
            try:
                address,_expiry=lookup_session(request.headers.get("authorization"))
                if hmac.compare_digest(address.lower(),watch.lower()):
                    accepted_gate.check()
                    return
            except HTTPException as exc:
                if exc.status_code!=401: raise
        rejected_gate.check()
        raise HTTPException(401,"Credencial API ausente o incorrecta")
    protected=[Depends(authenticate)]
    app.add_middleware(RequestGuard)
    # Safe public status: only chain ID and latest block; do not disclose
    # configured wallet, API key hash, RPC URL or private configuration.
    status_lock=Lock()
    status_cache={"until":0.0,"data":None}
    @app.get("/v1/public/status")
    def public_status():
        with status_lock:
            now=time.monotonic()
            if now < status_cache["until"]:
                return status_cache["data"]
            result={"api":"online","mode":"test","version":VERSION,"network":"Ethereum Sepolia",
                    "chain_id":11155111,"connected":False,"block_number":None,
                    "checked_at":int(time.time()),"read_only":True,
                    "siwe":"eip-4361-eoa","quantum_shield":"experimental-off-chain"}
            if rpc is not None and chain==11155111:
                try:
                    rpc.validate_chain(chain)
                    result["block_number"]=rpc.quantity(rpc.call("eth_blockNumber",[]))
                    result["connected"]=True
                except HTTPException:
                    pass
            result["checked_at"]=int(time.time())
            status_cache.update(until=time.monotonic()+30,data=result)
            return result

    @app.get("/",include_in_schema=False)
    def public_dashboard():
        return FileResponse(ROOT/"public/index.html",headers={"Content-Security-Policy":"default-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
    @app.get("/public/status.js",include_in_schema=False)
    def public_dashboard_js(): return FileResponse(ROOT/"public/status.js",media_type="application/javascript")
    @app.get("/public/status.css",include_in_schema=False)
    def public_dashboard_css(): return FileResponse(ROOT/"public/status.css",media_type="text/css")

    @app.get("/tokens",include_in_schema=False)
    def personal_tokens_page():
        return FileResponse(ROOT/"public/tokens.html",headers={"Content-Security-Policy":"default-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
    @app.get("/public/tokens.js",include_in_schema=False)
    def personal_tokens_js(): return FileResponse(ROOT/"public/tokens.js",media_type="application/javascript")
    @app.get("/public/sky-artifact.json",include_in_schema=False)
    def sky_artifact(): return FileResponse(ROOT/"public/sky-artifact.json",media_type="application/json")

    @app.get("/public/genesis-artifact.json",include_in_schema=False)
    def genesis_artifact(): return FileResponse(ROOT/"public/genesis-artifact.json",media_type="application/json")
    @app.get("/public/genesis.svg",include_in_schema=False)
    def genesis_art(): return FileResponse(ROOT/"public/genesis.svg",media_type="image/svg+xml",headers={"Content-Security-Policy":"default-src 'none'; style-src 'none'; sandbox"})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request,exc):
        return JSONResponse({"detail":"Campos o formato de solicitud inválidos"},status_code=422)

    if os.environ.get("SKAY_LAB_UI","1")=="1":
        @app.get("/lab",include_in_schema=False)
        def lab_page():
            return FileResponse(ROOT/"lab/index.html",headers={"Content-Security-Policy":"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
        @app.get("/lab/app.js",include_in_schema=False)
        def lab_script():return FileResponse(ROOT/"lab/app.js",media_type="application/javascript")
        @app.get("/lab/style.css",include_in_schema=False)
        def lab_style():return FileResponse(ROOT/"lab/style.css",media_type="text/css")
    @app.get("/health")
    def health(): return {"service":"skaycripto-api","status":"ok","mode":"test"}

    @app.get("/v1/status",dependencies=protected)
    def status():
        return {"project":"skaycripto.net","version":VERSION,"mode":"test","rpc_configured":rpc is not None,
            "chain_id":chain,"account":"0x"+account.hex(),"signatures":["ECDSA-secp256k1","ML-DSA-65"],
            "broadcast_enabled":False,"contract_deployed_by_api":False,"watch_address_configured":watch is not None}

    @app.get("/v1/optimization",dependencies=protected)
    def optimization():
        report=json.loads((ROOT/"AI_REPORT.json").read_text())
        return {"type":"historical_local_benchmark","live":False,"report":report}

    @app.get("/v1/shield/public-key",dependencies=protected)
    def public_keys():
        from cryptography.hazmat.primitives import serialization
        pk=classic.public_bytes(serialization.Encoding.X962,serialization.PublicFormat.CompressedPoint)
        pq_raw=pq.public_bytes_raw()
        return {"classic_public_key":"0x"+pk.hex(),"pq_public_key":"0x"+pq_raw.hex(),"pq_fingerprint_sha256":hashlib.sha256(pq_raw).hexdigest(),"scope":"laboratory keys, not MetaMask ownership"}
    @app.post("/v1/shield/verify",dependencies=protected)
    @app.post("/v1/verify",dependencies=protected)
    def verify(req:VerifyRequest):
        op=Transfer(req.chain_id,fromhex(req.account),fromhex(req.recipient),int(req.amount_wei),req.nonce,req.deadline)
        def result(valid,reason):
            return {"valid":valid,"reason":reason,"scope":"off-chain demo signatures only",
                    "transaction_broadcast":False,"nonce_consumed":False}
        if op.chain_id!=chain or op.account!=account: return result(False,"wrong_chain_or_account")
        if op.deadline<int(time.time()): return result(False,"expired")
        try: msg=op.message()
        except Rejected: return result(False,"invalid_message")
        try: classic.verify(fromhex(req.signature_classic),msg,ec.ECDSA(hashes.SHA256()))
        except (InvalidSignature,ValueError): return result(False,"invalid_classic_signature")
        try: pq.verify(fromhex(req.signature_pq),msg)
        except (InvalidSignature,ValueError): return result(False,"invalid_post_quantum_signature")
        return result(True,"both_signatures_valid")

    def require_rpc():
        if rpc is None: raise HTTPException(503,"RPC no configurada")
        rpc.validate_chain(chain)
        return rpc

    @app.get("/v1/network",dependencies=protected)
    def network():
        node=require_rpc()
        return {"chain_id":chain,"block_number":node.quantity(node.call("eth_blockNumber",[])),"read_only":True}

    @app.get("/v1/sepolia/status",dependencies=protected)
    def sepolia_status():
        if chain!=11155111:raise HTTPException(409,"Configura una identidad Sepolia de pruebas")
        return network()
    @app.get("/v1/wallet",dependencies=protected)
    def wallet():
        if watch is None:raise HTTPException(503,"Dirección pública de consulta no configurada")
        node=require_rpc()
        return {"chain_id":chain,"address":watch,
                "balance_wei":str(node.quantity(node.call("eth_getBalance",[watch,"latest"]))),
                "transaction_count":node.quantity(node.call("eth_getTransactionCount",[watch,"latest"])),
                "scope":"read-only testnet; not proof of ownership or private-key access"}
    @app.get("/v1/transactions/{tx_hash}",dependencies=protected)
    def transaction(tx_hash:str):
        if not re.fullmatch(r"0x[0-9a-fA-F]{64}",tx_hash): raise HTTPException(400,"Hash inválido")
        node=require_rpc()
        receipt=node.call("eth_getTransactionReceipt",[tx_hash])
        if receipt is None: raise HTTPException(404,"Recibo no encontrado")
        if not isinstance(receipt,dict) or str(receipt.get("transactionHash","")).lower()!=tx_hash.lower():
            raise HTTPException(502,"Recibo inválido")
        status=node.quantity(receipt.get("status"))
        if status not in {0,1}: raise HTTPException(502,"Estado del recibo inválido")
        return {"transaction_hash":tx_hash,"chain_id":chain,
                "block_number":node.quantity(receipt.get("blockNumber")),
                "evm_success":status==1,"scope":"receipt only, not proof of post-quantum authorization"}
    return app
