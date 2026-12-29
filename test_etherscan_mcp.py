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
