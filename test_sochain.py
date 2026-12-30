import asyncio
import json
import unittest
from unittest.mock import patch, AsyncMock

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
import sochain_read as s

DATA = {"block_count": 100, "best_block_hash": "a"*64, "mempool": {"mempool_txs": 2}}
app = FastAPI()
app.include_router(s.router)

class ReadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        s._budget.update(minute=0, day=0, per_minute=0, per_day=0)
        s._budget_lock = asyncio.Lock()
        s._slot = asyncio.Semaphore(1)

    async def test_rest_keyless_fixed_endpoint(self):
        calls = []
        def upstream(req):
            calls.append(req)
            return httpx.Response(200, json={"status":"success","data":DATA})
        real = httpx.AsyncClient
        with patch.object(s.httpx, "AsyncClient", side_effect=lambda **kw: real(transport=httpx.MockTransport(upstream), **kw)):
            result = await s.read("rest", "network_info", "BTCTEST")
        self.assertEqual(result["data"]["block_count"],100)
        self.assertEqual(str(calls[0].url),s.REST+"network_info/BTCTEST")
        self.assertEqual(calls[0].method,"GET")
        self.assertNotIn("API-KEY",calls[0].headers)
        self.assertNotIn("Authorization",calls[0].headers)

    async def test_mcp_session_sse_and_allowlist(self):
        calls = []
        def upstream(req):
            calls.append(req)
            self.assertEqual(str(req.url),s.MCP)
            self.assertNotIn("Authorization", req.headers)
            if req.method == "DELETE":
                return httpx.Response(204)
            body = json.loads(req.content)
            if body["method"] == "initialize":
                return httpx.Response(200,json={"jsonrpc":"2.0","id":body["id"],"result":{"protocolVersion":"2025-11-25"}},headers={"Mcp-Session-Id":"mock-session"})
            self.assertEqual(req.headers["Mcp-Session-Id"],"mock-session")
            if body["method"] == "notifications/initialized":
                self.assertNotIn("id",body)
                return httpx.Response(202)
            self.assertEqual(body["method"],"tools/call")
            self.assertEqual(body["params"],{"name":"get_network_info","arguments":{"network":"BTCTEST"}})
            payload = {"jsonrpc":"2.0","id":body["id"],"result":{"content":[{"type":"text","text":json.dumps({"status":"success","data":DATA})}]}}
            return httpx.Response(200,text="data: "+json.dumps(payload)+"\n\n",headers={"Content-Type":"text/event-stream"})
        real=httpx.AsyncClient
        with patch.object(s.httpx,"AsyncClient",side_effect=lambda **kw: real(transport=httpx.MockTransport(upstream),**kw)):
            result=await s.read("mcp","network_info","BTCTEST")
        self.assertEqual(result["data"]["best_block_hash"],"a"*64)
        self.assertEqual([c.method for c in calls],["POST","POST","POST","DELETE"])

    async def test_transaction_status_not_rest_envelope(self):
        data = {"network":"BTCTEST","hash":"b"*64,"status":"mined","confirmations":1}
        self.assertEqual(s.normalize("transaction_status",data,"BTCTEST","b"*64),data)
        self.assertEqual(s.normalize("transaction_status",{"status":"success","data":data},"BTCTEST","b"*64),data)
        with self.assertRaises(ValueError):
            s.normalize("transaction_status",data,"BTCTEST","a"*64)

    async def test_failure_and_quota(self):
        real=httpx.AsyncClient
        for status in (429,503,302):
            def upstream(req): return httpx.Response(status, headers={"Location":"https://other.invalid"})
            with patch.object(s.httpx,"AsyncClient",side_effect=lambda **kw: real(transport=httpx.MockTransport(upstream),**kw)):
                with self.assertRaises(s.HTTPException) as cm:
                    await s.read("rest","network_info","BTC")
            self.assertEqual(cm.exception.status_code,429 if status==429 else 503)
        await s.reserve(13)
        with self.assertRaises(s.HTTPException) as cm: await s.reserve(1)
        self.assertEqual(cm.exception.status_code,429)

    async def test_invalid_upstream_and_forbidden_operation(self):
        for invalid in ([],{"status":"fail"},{"block_count":True,"best_block_hash":"a"*64}):
            with self.assertRaises(ValueError): s.normalize("network_info",invalid)
        with self.assertRaises(s.HTTPException): await s.read("rest","send_transaction","BTC")

class Routes(unittest.TestCase):
    def test_routes_and_validation(self):
        c=TestClient(app)
        self.assertEqual(c.get("/beta/sochain/networks").json()["default"],"BTCTEST")
        self.assertEqual(c.get("/beta/sochain/rest/network/ETH").status_code,422)
        self.assertEqual(c.get("/beta/sochain/other/network/BTC").status_code,422)
        self.assertEqual(c.post("/beta/sochain/rest/network/BTC").status_code,405)
        self.assertEqual(c.get("/beta/sochain/rest/balance/BTC/invalid").status_code,401)
        with patch.object(s,"authenticated"), patch.object(s,"read",new_callable=AsyncMock,return_value={"read_only":True}) as read:
            self.assertEqual(c.get("/beta/sochain/rest/balance/BTC/invalid").status_code,422)
            self.assertEqual(c.get("/beta/sochain/rest/balance/BTC/1BoatSLRHtKNngkdXEeobR76b53LETtpyT").status_code,200)
            read.assert_awaited_once_with("rest","balance","BTC","1BoatSLRHtKNngkdXEeobR76b53LETtpyT")
        self.assertFalse(s.valid_address("BTCTEST","1BoatSLRHtKNngkdXEeobR76b53LETtpyT"))
    def test_no_write_route(self):
        self.assertTrue(all(r.methods=={"GET"} for r in s.router.routes))
