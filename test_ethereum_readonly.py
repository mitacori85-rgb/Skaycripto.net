import json
import unittest
import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from ethereum_readonly import make_router

class ReadOnlyTests(unittest.TestCase):
    def make(self, result, chain="0xaa36a7", limit=30):
        calls=[]
        def handle(req):
            p=json.loads(req.content);calls.append(p["method"])
            value=chain if p["method"]=="eth_chainId" else result.get(p["method"])
            return httpx.Response(200,json={"jsonrpc":"2.0","id":1,"result":value})
        app=FastAPI();app.include_router(make_router("https://rpc.invalid",httpx.MockTransport(handle),limit))
        return TestClient(app),calls
    def test_network(self):
        c,calls=self.make({"eth_blockNumber":"0x10"})
        self.assertEqual(c.get("/v1/network").json()["block_number"],16)
        self.assertEqual(calls,["eth_chainId","eth_blockNumber"])
    def test_wrong_chain(self):
        c,calls=self.make({},chain="0x1")
        self.assertEqual(c.get("/v1/network").status_code,503)
        self.assertEqual(calls,["eth_chainId"])
    def test_latest(self):
        c,_=self.make({"eth_getBlockByNumber":{"number":"0x10","hash":"0x"+"11"*32,"timestamp":"0x1234","transactions":[],"gasUsed":"0x1"}})
        r=c.get("/v1/blocks/latest");self.assertEqual(r.status_code,200);self.assertEqual(r.json()["gas_used"],"1")
    def test_gas(self):
        c,_=self.make({"eth_gasPrice":"0x3b9aca01"})
        self.assertEqual(c.get("/v1/gas").json()["gas_price_gwei"],"1.000000001")
    def test_wallet(self):
        c,calls=self.make({"eth_getBalance":"0x1"})
        self.assertEqual(c.get("/v1/wallet/0x"+"11"*20).json()["balance_test_eth"],"0.000000000000000001")
        self.assertEqual(calls,["eth_chainId","eth_getBalance"])
    def test_invalid_address(self):
        c,calls=self.make({})
        self.assertEqual(c.get("/v1/wallet/no").status_code,422);self.assertEqual(calls,[])
    def test_receipt(self):
        h="0x"+"11"*32
        c,_=self.make({"eth_getTransactionReceipt":{"transactionHash":h,"blockNumber":"0x3","gasUsed":"0x5208","status":"0x1"}})
        self.assertTrue(c.get("/v1/transactions/"+h).json()["evm_success"])
    def test_no_receipt(self):
        c,_=self.make({"eth_getTransactionReceipt":None});self.assertEqual(c.get("/v1/transactions/0x"+"11"*32).status_code,404)
    def test_bad_hash(self):
        c,calls=self.make({});self.assertEqual(c.get("/v1/transactions/bad").status_code,422);self.assertEqual(calls,[])
    def test_no_broadcast(self):
        c,calls=self.make({});self.assertEqual(c.post("/v1/transactions",json={"private_key":"never"}).status_code,404);self.assertEqual(calls,[])
    def test_bad_rpc(self):
        c,_=self.make({"eth_blockNumber":"bad"});self.assertEqual(c.get("/v1/network").status_code,502)
    def test_rate_limit(self):
        c,_=self.make({"eth_blockNumber":"0x10"},limit=1)
        self.assertEqual(c.get("/v1/network").status_code,200);self.assertEqual(c.get("/v1/network").status_code,429)
