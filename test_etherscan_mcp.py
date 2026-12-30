import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient
from beta import app
from etherscan_mcp import Mcp, KEYLESS, AUTH, CHAIN_ID, configuration, decode_message, router

ADDRESS = "0x" + "12"*20
HASH = "0x" + "ab"*32


class McpTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_handshake_forced_chain_sse_and_allowlist(self):
        requests = []
        def reply(req):
            data = json.loads(req.content)
            requests.append(data)
            if data["method"] == "notifications/initialized":
                self.assertEqual(req.headers["MCP-Protocol-Version"], "2025-11-25")
                self.assertEqual(req.headers["Mcp-Session-Id"], "test-session")
                return httpx.Response(202)
            if data["method"] == "initialize":
                result = {"protocolVersion": "2025-11-25"}
                return httpx.Response(200, json={"jsonrpc":"2.0","id":data["id"],"result":result},
                                      headers={"Mcp-Session-Id":"test-session"})
            self.assertEqual(data["params"]["arguments"]["chainid"], str(CHAIN_ID))
            result = {"structuredContent":{"data":{"ok":True,"status":"1","result":"123"}}}
            obj = {"jsonrpc":"2.0","id":data["id"],"result":result}
            return httpx.Response(200, text="event: message\ndata: "+json.dumps(obj)+"\n\n",
                                  headers={"content-type":"text/event-stream"})
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            m = Mcp(client, KEYLESS, {})
            await m.initialize()
            self.assertEqual(await m.tool("get_native_balance", {"address":ADDRESS,"chainid":"1"}),"123")
            with self.assertRaises(ValueError):
                await m.tool("eth_sendRawTransaction", {})
        self.assertEqual(len(requests),3)

    def test_bad_protocol_data(self):
        with self.assertRaises(ValueError):
            decode_message(b'{"jsonrpc":"2.0","id":1,"error":{}}',"application/json",1)
        with self.assertRaises(ValueError):
            decode_message(b'{"jsonrpc":"2.0","id":2,"result":{}}',"application/json",1)

    def test_keyless_and_authenticated_config(self):
        with patch.dict(os.environ, {"ETHERSCAN_MCP_MODE":"keyless","ETHERSCAN_API_KEY":"FAKEKEY123"}):
            self.assertEqual(configuration(),("keyless",KEYLESS,{}))
        with patch.dict(os.environ, {"ETHERSCAN_MCP_MODE":"authenticated","ETHERSCAN_API_KEY":"FAKEKEY123"}):
            self.assertEqual(configuration(),("authenticated",AUTH,{"Authorization":"Bearer FAKEKEY123"}))
        with patch.dict(os.environ, {"ETHERSCAN_MCP_MODE":"authenticated","ETHERSCAN_API_KEY":""}):
            with self.assertRaises(Exception):
                configuration()


class McpRoutesTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        wallet = Account.create()
        c = self.client.post("/auth/nonce", json={"address": wallet.address}).json()
        sig = wallet.sign_message(encode_defunct(text=c["message"])).signature.hex()
        verification = self.client.post("/auth/verify",json={
            "nonce": c["nonce"], "message":c["message"],"signature":"0x"+sig.removeprefix("0x")
        })
        self.headers={"Authorization":"Bearer "+verification.json()["access_token"]}
        self.base="/beta/web3/etherscan"

    def tearDown(self):
        self.client.post("/auth/logout",headers=self.headers)

    def test_auth_required_and_invalid_inputs(self):
        with patch("etherscan_mcp.run_tools", new_callable=AsyncMock) as upstream:
            self.assertEqual(self.client.get(self.base+"/balance/"+ADDRESS).status_code,401)
            self.assertEqual(self.client.get(self.base+"/balance/invalid",headers=self.headers).status_code,422)
            self.assertEqual(self.client.get(self.base+"/transactions/"+ADDRESS+"?limit=26",headers=self.headers).status_code,422)
            self.assertEqual(self.client.get(self.base+"/logs/"+ADDRESS+"?start=2&end=8000",headers=self.headers).status_code,422)
            upstream.assert_not_called()

    def test_read_routes_and_chain_envelope(self):
        routes = {
            "/balance/"+ADDRESS:"get_native_balance",
            "/transactions/"+ADDRESS:"get_transactions",
            "/transfers/"+ADDRESS+"?standard=erc721":"get_token_transfers",
            "/contracts/"+ADDRESS+"/source":"get_contract_source",
            "/contracts/"+ADDRESS+"/abi":"get_contract_abi",
            "/transactions/status/"+HASH:"get_transaction_status",
            "/logs/"+ADDRESS+"?start=10&end=20":"get_logs",
        }
        with patch("etherscan_mcp.run_tools",new_callable=AsyncMock,return_value=("keyless",[[]])) as upstream:
            for path, tool in routes.items():
                with self.subTest(path=path):
                    r=self.client.get(self.base+path,headers=self.headers)
                    self.assertEqual(r.status_code,200)
                    self.assertEqual(r.json()["tool"],tool)
                    self.assertEqual(r.json()["chain_id"],CHAIN_ID)
                    self.assertTrue(r.json()["read_only"])
                    self.assertEqual(upstream.call_args.args[0][0][0],tool)
                    self.assertNotIn("authorization",str(upstream.call_args).lower())

    def test_status_real_probe_required(self):
        with patch("etherscan_mcp._status_cache", {"until":0,"data":None}), patch.dict(os.environ,{"ETHERSCAN_MCP_MODE":"keyless"}), patch("etherscan_mcp.run_tools",new_callable=AsyncMock,return_value=("keyless",[{"result":[{"chainid":str(CHAIN_ID)}]},"123"])):
            r=self.client.get(self.base+"/status")
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.json()["live_balance_probe"])
        with patch("etherscan_mcp._status_cache", {"until":0,"data":None}), patch.dict(os.environ,{"ETHERSCAN_MCP_MODE":"keyless"}), patch("etherscan_mcp.run_tools",new_callable=AsyncMock,return_value=("keyless",[{"result":[{"chainid":"1"}]},"123"])):
            self.assertEqual(self.client.get(self.base+"/status").status_code,503)


class ProviderLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_http_200_with_hourly_quota(self):
        from etherscan_mcp import ProviderLimit
        data = {"ok":False,"error":"private upstream text","details":{"httpStatus":429,"rateLimitScope":"hourly"}}
        def reply(req):
            body=json.loads(req.content)
            return httpx.Response(200,json={"jsonrpc":"2.0","id":body["id"],"result":{
                "isError":True,"content":[{"type":"text","text":json.dumps(data)}]}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as c:
            with self.assertRaises(ProviderLimit) as cm:
                await Mcp(c,KEYLESS,{}).tool("get_native_balance",{"address":ADDRESS})
        self.assertEqual(cm.exception.status_code,429)
        self.assertEqual(cm.exception.headers["Retry-After"],"3600")
        self.assertNotIn("private upstream text",str(cm.exception.detail))

    async def test_http_429_retry_after(self):
        from etherscan_mcp import ProviderLimit
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda req:httpx.Response(429,headers={"Retry-After":"120"}))) as c:
            with self.assertRaises(ProviderLimit) as cm:
                await Mcp(c,KEYLESS,{}).initialize()
        self.assertEqual(cm.exception.wait,120)

    async def test_cooldown_suppresses_repeat_calls(self):
        import asyncio
        import etherscan_mcp as e
        c=AsyncMock()
        c.initialize=AsyncMock()
        c.tool=AsyncMock(side_effect=e.ProviderLimit("hourly"))
        with patch.object(e,"Mcp",return_value=c),patch.object(e,"_slot",asyncio.Semaphore(1)),\
             patch.object(e,"_cooldown",{}),patch.object(e,"_status_cache",{"until":0,"data":None}),\
             patch.object(e,"reserve",new_callable=AsyncMock),patch.dict(os.environ,{"ETHERSCAN_MCP_MODE":"keyless"}):
            for _ in range(2):
                with self.assertRaises(e.ProviderLimit):
                    await e.run_tools([("get_native_balance",{"address":ADDRESS})])
            c.tool.assert_awaited_once()
            status=await e.status()
            self.assertEqual(status["state"],"rate_limited")
            self.assertFalse(status["connected"])
            self.assertEqual(status["fallback_endpoint"],"/sepolia/status")
            self.assertGreater(status["retry_after_seconds"],0)

class ProviderLimitRoutes(unittest.TestCase):
    def test_status_and_data_error_semantics(self):
        import etherscan_mcp as e
        c=TestClient(app)
        with patch.object(e,"_cooldown",{}),patch.object(e,"_status_cache",{"until":0,"data":None}),\
             patch.object(e,"run_tools",new_callable=AsyncMock,side_effect=e.ProviderLimit("hourly")),\
             patch.dict(os.environ,{"ETHERSCAN_MCP_MODE":"keyless"}):
            response=c.get("/beta/web3/etherscan/status")
            self.assertEqual(response.status_code,200)
            self.assertFalse(response.json()["connected"])
            self.assertFalse(response.json()["live_balance_probe"])
            self.assertEqual(response.json()["rate_limit_scope"],"hourly")
            with patch.object(e,"authenticated"):
                response=c.get("/beta/web3/etherscan/balance/"+ADDRESS)
                self.assertEqual(response.status_code,429)
                self.assertEqual(response.headers["Retry-After"],"3600")
                self.assertEqual(response.json()["detail"]["code"],"etherscan_rate_limited")

class RestV2Tests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_chain_and_read_only_request(self):
        from etherscan_mcp import v2_block_number, V2_URL
        def reply(req):
            self.assertEqual(req.method, "GET")
            self.assertEqual(str(req.url.copy_with(query=None)), V2_URL)
            self.assertEqual(dict(req.url.params), {
                "chainid": "11155111", "module": "proxy",
                "action": "eth_blockNumber", "apikey": "FAKEKEY123"})
            return httpx.Response(200, json={"jsonrpc":"2.0","id":83,"result":"0x2a"})
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            self.assertEqual(await v2_block_number(client, "FAKEKEY123"), 42)

    async def test_missing_chain_error_is_not_success_and_no_secret(self):
        from etherscan_mcp import v2_block_number
        from fastapi import HTTPException
        def reply(req):
            return httpx.Response(200, json={"status":"0","message":"NOTOK",
                "result":"Missing or unsupported chainid parameter FAKEKEY123"})
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            with self.assertRaises(HTTPException) as cm:
                await v2_block_number(client, "FAKEKEY123")
        self.assertEqual(cm.exception.status_code, 503)
        self.assertNotIn("FAKEKEY123", str(cm.exception.detail))

    async def test_rate_limit_no_retry(self):
        from etherscan_mcp import v2_block_number, ProviderLimit
        calls = []
        def reply(req):
            calls.append(req)
            return httpx.Response(429, headers={"Retry-After":"120"})
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            with self.assertRaises(ProviderLimit) as cm:
                await v2_block_number(client, "FAKEKEY123")
        self.assertEqual(cm.exception.wait, 120)
        self.assertEqual(len(calls), 1)


class RestV2IntegrationTests(unittest.TestCase):
    def test_disabled_and_auth_required(self):
        import etherscan_mcp as e
        client = TestClient(app)
        path = "/beta/web3/etherscan/v2/status"
        with patch.dict(os.environ, {"ETHERSCAN_V2_ENABLED":"false"}), \
             patch.object(e, "v2_block_number", new_callable=AsyncMock) as upstream:
            self.assertEqual(client.get(path).status_code, 401)
            with patch.object(e, "authenticated"):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["state"], "disabled")
                self.assertEqual(response.json()["chain_id"], 11155111)
                self.assertFalse(response.json()["connected"])
            upstream.assert_not_called()

    def test_health_and_quantum_shield_local(self):
        client = TestClient(app)
        self.assertEqual(client.get("/health").json()["status"], "ok")
        shield = client.get("/beta/shield")
        self.assertEqual(shield.status_code, 200)
        data = shield.json()
        for field in ("valid", "tamper_rejected", "replay_rejected"):
            self.assertTrue(data[field])
        self.assertFalse(data["broadcast"])
        self.assertFalse(data["real_funds"])
