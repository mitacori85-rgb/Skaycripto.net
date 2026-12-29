"""Read-only Ethereum Sepolia routes. Never accepts a key or sends a transaction."""
from datetime import datetime, timezone
from threading import Lock
import re
import time
import asyncio
import httpx
from fastapi import APIRouter, Depends, HTTPException
from eth_utils import is_address, to_checksum_address

CHAIN_ID = 11155111
METHODS = frozenset({"eth_chainId", "eth_blockNumber", "eth_getBlockByNumber",
                     "eth_gasPrice", "eth_getBalance", "eth_getTransactionCount",
                     "eth_getTransactionReceipt"})

class ReadGate:
    def __init__(self, limit=30):
        self.limit, self.start, self.count, self.lock = limit, time.monotonic(), 0, Lock()
    def __call__(self):
        with self.lock:
            now=time.monotonic()
            if now-self.start>=60: self.start,self.count=now,0
            if self.count>=self.limit:
                raise HTTPException(429,"Límite de consultas RPC",headers={"Retry-After":str(max(1,int(60-(now-self.start))+1))})
            self.count+=1

def integer(value):
    if not isinstance(value,str) or not re.fullmatch(r"0x[0-9a-fA-F]+",value):
        raise ValueError("Invalid RPC quantity")
    return int(value,16)

def hash_value(value):
    if not isinstance(value,str) or not re.fullmatch(r"0x[0-9a-fA-F]{64}",value):
        raise ValueError("Invalid RPC hash")
    return value

def eth_string(value):
    quotient,remainder=divmod(value,10**18)
    return f"{quotient}.{remainder:018d}".rstrip("0").rstrip(".") if remainder else str(quotient)

def make_router(rpc_url, transport=None, limit=30):
    router=APIRouter(prefix="/v1",tags=["Ethereum Sepolia: solo lectura"])
    gate=ReadGate(limit)
    # Bounded concurrency for the public read-only service, independent of SIWE.
    semaphore=asyncio.Semaphore(4)
    async def rpc(client, method, params=None):
        if method not in METHODS: raise ValueError("Disallowed RPC method")
        res=await client.post(rpc_url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params or []})
        res.raise_for_status()
        payload=res.json()
        if not isinstance(payload,dict) or payload.get("jsonrpc")!="2.0" or payload.get("id")!=1 or "error" in payload or "result" not in payload:
            raise ValueError("Invalid RPC response")
        return payload["result"]
    async def checked(method,params=None,parse=lambda result:result):
        if not rpc_url or not rpc_url.startswith("https://"):
            raise HTTPException(503,"Sepolia RPC no configurada")
        try:
            async with semaphore, httpx.AsyncClient(timeout=6,follow_redirects=False,transport=transport) as client:
                if integer(await rpc(client,"eth_chainId"))!=CHAIN_ID:
                    raise HTTPException(503,"El proveedor RPC no corresponde a Sepolia")
                return parse(await rpc(client,method,params))
        except HTTPException: raise
        except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
            raise HTTPException(502,"Sepolia RPC no disponible o respuesta inválida") from None

    @router.get("/network", dependencies=[Depends(gate)])
    async def network():
        return {"network":"Ethereum Sepolia","chain_id":CHAIN_ID,
                "block_number":await checked("eth_blockNumber",parse=integer),"connected":True,"read_only":True}

    @router.get("/blocks/latest",dependencies=[Depends(gate)])
    async def latest_block():
        def parse(block):
            if not isinstance(block,dict): raise ValueError("Invalid block")
            tx=block["transactions"]
            if not isinstance(tx,list): raise ValueError("Invalid transaction list")
            return {"block_number":integer(block["number"]),"block_hash":hash_value(block["hash"]),
                    "timestamp":datetime.fromtimestamp(integer(block["timestamp"]),timezone.utc).isoformat(),
                    "transaction_count":len(tx),"gas_used":str(integer(block["gasUsed"]))}
        return {"chain_id":CHAIN_ID,"read_only":True,**await checked("eth_getBlockByNumber",["latest",False],parse)}

    @router.get("/gas",dependencies=[Depends(gate)])
    async def gas():
        price=await checked("eth_gasPrice",parse=integer)
        whole,frac=divmod(price,10**9)
        return {"chain_id":CHAIN_ID,"gas_price_wei":str(price),
                "gas_price_gwei":(f"{whole}.{frac:09d}".rstrip("0").rstrip(".") if frac else str(whole)),
                "estimate_only":True,"read_only":True}

    @router.get("/wallet/{address}",dependencies=[Depends(gate)])
    async def wallet(address:str):
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}",address) or not is_address(address):
            raise HTTPException(422,"Dirección Ethereum inválida")
        addr=to_checksum_address(address)
        amount=await checked("eth_getBalance",[addr.lower(),"latest"],integer)
        return {"address":addr,"chain_id":CHAIN_ID,"balance_wei":str(amount),
                "balance_test_eth":eth_string(amount),"read_only":True}

    @router.get("/transactions/{tx_hash}",dependencies=[Depends(gate)])
    async def receipt(tx_hash:str):
        if not re.fullmatch(r"0x[0-9a-fA-F]{64}",tx_hash):
            raise HTTPException(422,"Hash de transacción inválido")
        def parse(rec):
            if rec is None: raise HTTPException(404,"Recibo no encontrado o aún pendiente")
            if not isinstance(rec,dict) or hash_value(rec["transactionHash"]).lower()!=tx_hash.lower():
                raise ValueError("Receipt mismatch")
            status=integer(rec["status"])
            if status not in (0,1): raise ValueError("Invalid receipt status")
            return {"transaction_hash":hash_value(rec["transactionHash"]),"block_number":integer(rec["blockNumber"]),
                    "gas_used":str(integer(rec["gasUsed"])),"evm_success":status==1}
        return {"chain_id":CHAIN_ID,"read_only":True,**await checked("eth_getTransactionReceipt",[tx_hash],parse)}

    return router
