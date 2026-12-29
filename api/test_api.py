import json
import secrets
import tempfile
import time
import unittest
from pathlib import Path
import httpx
from fastapi.testclient import TestClient
from api import create_app,RPC
from setup_demo import create_demo

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"config.json"
        self.key="skay_test_"+secrets.token_urlsafe(32)
        _,self.fixture=create_demo(self.tmp.name,self.key)
        self.headers={"X-API-Key":self.key}
        self.client=TestClient(create_app(self.path))
    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()
    def test_health(self): self.assertEqual(self.client.get("/health").status_code,200)
    def test_missing_key(self): self.assertEqual(self.client.get("/v1/status").status_code,401)
    def test_bad_key(self): self.assertEqual(self.client.get("/v1/status",headers={"X-API-Key":"wrong"}).status_code,401)
    def test_status(self):
        r=self.client.get("/v1/status",headers=self.headers)
        self.assertEqual(r.status_code,200); self.assertFalse(r.json()["broadcast_enabled"])
    def verify(self,**changes):
        return self.client.post("/v1/verify",headers=self.headers,json={**self.fixture,**changes})
    def test_valid_signature(self): self.assertTrue(self.verify().json()["valid"])
    def test_invalid_pq(self):
        s=self.fixture["signature_pq"]; changed="0x"+("01" if s[2:4]=="00" else "00")+s[4:]
        self.assertEqual(self.verify(signature_pq=changed).json()["reason"],"invalid_post_quantum_signature")
    def test_invalid_classic(self):
        s=self.fixture["signature_classic"]; changed="0x00"+s[4:]
        self.assertEqual(self.verify(signature_classic=changed).json()["reason"],"invalid_classic_signature")
    def test_changed_recipient(self): self.assertFalse(self.verify(recipient="0x"+"22"*20).json()["valid"])
    def test_changed_amount(self): self.assertFalse(self.verify(amount_wei="2").json()["valid"])
    def test_expired(self): self.assertEqual(self.verify(deadline=int(time.time())-1).json()["reason"],"expired")
    def test_wrong_chain(self): self.assertEqual(self.verify(chain_id=1).json()["reason"],"wrong_chain_or_account")
    def test_wrong_account(self): self.assertEqual(self.verify(account="0x"+"99"*20).json()["reason"],"wrong_chain_or_account")
    def test_malformed(self): self.assertEqual(self.verify(signature_pq="0x00").status_code,422)
    def test_extra_key(self): self.assertEqual(self.verify(private_key="do not accept").status_code,422)
    def test_no_rpc(self): self.assertEqual(self.client.get("/v1/network",headers=self.headers).status_code,503)
    def test_optimization_report(self): self.assertFalse(self.client.get("/v1/optimization",headers=self.headers).json()["live"])
    def test_large_body(self):
        self.assertEqual(self.client.post("/v1/verify",headers={**self.headers,"Content-Type":"application/json"},content=b"x"*20001).status_code,413)
    def test_tx_hash_invalid(self): self.assertEqual(self.client.get("/v1/transactions/no",headers=self.headers).status_code,400)
    def test_repeat_is_verification_only(self):
        for _ in range(2):
            r=self.verify().json(); self.assertTrue(r["valid"]); self.assertFalse(r["nonce_consumed"])
    def test_rpc_readonly_and_receipt(self):
        tx="0x"+"12"*32
        calls=[]
        def handle(req):
            body=json.loads(req.content); method=body["method"]; calls.append(method)
            result={"eth_chainId":"0x7a69","eth_blockNumber":"0x10","eth_getTransactionReceipt":{"transactionHash":tx,"blockNumber":"0xf","status":"0x1"}}[method]
            return httpx.Response(200,json={"jsonrpc":"2.0","id":1,"result":result})
        rpc=RPC("https://rpc.example",httpx.MockTransport(handle))
        with TestClient(create_app(self.path,rpc=rpc)) as c:
            self.assertEqual(c.get("/v1/network",headers=self.headers).json()["block_number"],16)
            self.assertTrue(c.get("/v1/transactions/"+tx,headers=self.headers).json()["evm_success"])
        self.assertEqual(calls,["eth_chainId","eth_blockNumber","eth_chainId","eth_getTransactionReceipt"])
        with self.assertRaises(ValueError): rpc.call("eth_sendRawTransaction",["0x00"])
    def test_rpc_wrong_chain(self):
        rpc=RPC("https://rpc.example",httpx.MockTransport(lambda req:httpx.Response(200,json={"jsonrpc":"2.0","id":1,"result":"0x1"})))
        with TestClient(create_app(self.path,rpc=rpc)) as c:
            self.assertEqual(c.get("/v1/network",headers=self.headers).status_code,409)
    def test_rpc_not_found(self):
        def handle(req):
            m=json.loads(req.content)["method"]
            return httpx.Response(200,json={"jsonrpc":"2.0","id":1,"result":"0x7a69" if m=="eth_chainId" else None})
        rpc=RPC("https://rpc.example",httpx.MockTransport(handle))
        with TestClient(create_app(self.path,rpc=rpc)) as c:
            self.assertEqual(c.get("/v1/transactions/0x"+"11"*32,headers=self.headers).status_code,404)

    def test_lab_panel(self):
        r=self.client.get("/lab")
        self.assertEqual(r.status_code,200)
        self.assertIn("Laboratorio Sepolia",r.text)
        self.assertIn("Content-Security-Policy",r.headers)
        self.assertIn("eth_requestAccounts",self.client.get("/lab/app.js").text)
    def test_no_signing(self):
        self.assertEqual(self.client.post("/v1/shield/sign",headers=self.headers,json={"message":"x"}).status_code,404)
    def test_no_wallet_config(self):
        self.assertEqual(self.client.get("/v1/wallet",headers=self.headers).status_code,503)
    def test_wrong_content_type(self):
        self.assertEqual(self.client.post("/v1/verify",headers=self.headers,content="x").status_code,415)
    def test_rate_limit(self):
        with TestClient(create_app(self.path,rate_limit=1)) as c:
            self.assertEqual(c.get("/v1/status",headers=self.headers).status_code,200)
            r=c.get("/v1/status",headers=self.headers)
            self.assertEqual(r.status_code,429);self.assertIn("Retry-After",r.headers)
    def test_public_keys(self):
        r=self.client.get("/v1/shield/public-key",headers=self.headers)
        self.assertEqual(r.status_code,200);self.assertEqual(len(r.json()["pq_public_key"]),3906)
        self.assertNotIn("private_key",r.json())
    def test_security_headers(self):
        r=self.client.get("/v1/status")
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertEqual(r.headers["x-frame-options"],"DENY")
    def test_receipt_missing_jsonrpc(self):
        rpc=RPC("https://rpc.example",httpx.MockTransport(lambda req:httpx.Response(200,json={"id":1,"result":"0x7a69"})))
        with TestClient(create_app(self.path,rpc=rpc)) as c:
            self.assertEqual(c.get("/v1/network",headers=self.headers).status_code,502)
    def test_sepolia_wallet(self):
        with tempfile.TemporaryDirectory() as tmp:
            addr="0x"+"12"*20
            key="skay_test_"+secrets.token_urlsafe(32)
            _,fixture=create_demo(tmp,key,11155111,addr)
            calls=[]
            def handle(req):
                b=json.loads(req.content); calls.append((b["method"],b["params"]))
                results={"eth_chainId":"0xaa36a7","eth_getBalance":"0x2a","eth_getTransactionCount":"0x3","eth_blockNumber":"0x10"}
                return httpx.Response(200,json={"jsonrpc":"2.0","id":1,"result":results[b["method"]]})
            with TestClient(create_app(Path(tmp)/"config.json",rpc=RPC("https://rpc.example",httpx.MockTransport(handle)))) as c:
                h={"X-API-Key":key}
                w=c.get("/v1/wallet",headers=h)
                self.assertEqual(w.json()["address"],addr);self.assertEqual(w.json()["balance_wei"],"42")
                self.assertTrue(c.post("/v1/verify",headers=h,json=fixture).json()["valid"])
                self.assertEqual(c.get("/v1/sepolia/status",headers=h).json()["chain_id"],11155111)
                self.assertEqual(calls[1],("eth_getBalance",[addr,"latest"]))
    def test_chunked_large_body(self):
        r=self.client.post("/v1/verify",headers={**self.headers,"Content-Type":"application/json"},content=iter([b"x"*11000,b"y"*11000]))
        self.assertEqual(r.status_code,413)

if __name__=="__main__": unittest.main(verbosity=2)
