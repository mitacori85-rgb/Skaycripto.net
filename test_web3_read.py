"""Regression tests: mocked RPC for deterministic negative cases; no network funds."""
import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import HTTPException
from fastapi.testclient import TestClient
from beta import app
import web3_read as web3
import app as auth

ADDRESS = "0x" + "11"*20
TX = "0x" + "ab"*32
BLOCK = {"number":"0x2a","hash":"0x"+"cd"*32,"timestamp":"0x100","transactions":[TX],"gasUsed":"0x5208"}
RECEIPT = {"transactionHash":TX,"blockNumber":"0x2a","from":ADDRESS,"to":None,"status":"0x1","gasUsed":"0x5208"}

class Web3Tests(unittest.TestCase):
    def setUp(self):
        app.middleware_stack = None  # Isolate process-local rate limits between tests.
        self.client = TestClient(app)
        self.wallet = Account.create()
    def auth(self, origin=None):
        headers = {"Origin":origin} if origin else {}
        c = self.client.post("/auth/nonce",json={"address":self.wallet.address},headers=headers)
        self.assertEqual(c.status_code,200)
        c = c.json()
        sig = "0x"+self.wallet.sign_message(encode_defunct(text=c["message"])).signature.hex().removeprefix("0x")
        payload={"nonce":c["nonce"],"message":c["message"],"signature":sig}
        v = self.client.post("/auth/verify",json=payload,headers=headers)
        self.assertEqual(v.status_code,200)
        return {"Authorization":"Bearer "+v.json()["access_token"]}

    def test_wallet_requires_siwe(self):
        with patch.object(web3,"read",new_callable=AsyncMock) as read:
            self.assertEqual(self.client.get("/beta/web3/wallet").status_code,401)
            read.assert_not_awaited()
    def test_wallet_exact_large_balance(self):
        headers=self.auth()
        with patch.object(web3,"read",new_callable=AsyncMock,side_effect=[hex(2**255), "0xa"]) as read:
            r=self.client.get("/beta/web3/wallet",headers=headers)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["balance_wei"],str(2**255))
            self.assertEqual(r.json()["address"],self.wallet.address)
            self.assertEqual(read.await_args_list[0].args,("eth_getBalance",[self.wallet.address,"latest"]))
    def test_block(self):
        with patch.object(web3,"read",new_callable=AsyncMock,return_value=BLOCK) as read:
            r=self.client.get("/beta/web3/blocks/42")
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["block_number"],42)
            self.assertEqual(r.json()["transaction_hashes"],[TX])
            read.assert_awaited_once_with("eth_getBlockByNumber",["0x2a",False])
    def test_wrong_block(self):
        with patch.object(web3,"read",new_callable=AsyncMock,return_value=BLOCK):
            self.assertEqual(self.client.get("/beta/web3/blocks/43").status_code,502)
    def test_block_missing(self):
        with patch.object(web3,"read",new_callable=AsyncMock,return_value=None):
            self.assertEqual(self.client.get("/beta/web3/blocks/latest").status_code,404)
    def test_receipt(self):
        with patch.object(web3,"read",new_callable=AsyncMock,return_value=RECEIPT):
            r=self.client.get("/beta/web3/transactions/"+TX)
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.json()["evm_success"])
            self.assertIsNone(r.json()["recipient"])
    def test_bad_receipt(self):
        with patch.object(web3,"read",new_callable=AsyncMock,return_value={**RECEIPT,"status":"0x2"}):
            self.assertEqual(self.client.get("/beta/web3/transactions/"+TX).status_code,502)
    def test_contract(self):
        with patch.object(web3,"read",new_callable=AsyncMock,return_value="0x6001"):
            r=self.client.get("/beta/web3/contracts/"+ADDRESS)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["bytecode_bytes"],2)
            self.assertFalse(r.json()["audited"])
    def test_bad_inputs_before_rpc(self):
        with patch.object(web3,"read",new_callable=AsyncMock) as read:
            for path in ("blocks/pending","blocks/-1","transactions/invalid","contracts/invalid"):
                self.assertEqual(self.client.get("/beta/web3/"+path).status_code,422)
            read.assert_not_awaited()
    def test_erc20_erc721(self):
        headers=self.auth()
        for standard in ("erc20","erc721"):
            with patch.object(web3,"read",new_callable=AsyncMock,return_value="0x"+format(1234,"064x")) as read:
                r=self.client.get("/beta/web3/tokens/"+ADDRESS,params={"standard":standard},headers=headers)
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.json()["balance_base_units"],"1234")
                self.assertFalse(r.json()["standard_certified"])
                method,params=read.await_args.args
                self.assertEqual(method,"eth_call")
                self.assertEqual(params[0]["data"],"0x70a08231"+self.wallet.address[2:].lower().zfill(64))
    def test_erc1155(self):
        headers=self.auth()
        with patch.object(web3,"read",new_callable=AsyncMock,return_value="0x"+format(2,"064x")) as read:
            r=self.client.get("/beta/web3/tokens/"+ADDRESS,params={"standard":"erc1155","token_id":"5"},headers=headers)
            self.assertEqual(r.status_code,200)
            self.assertEqual(read.await_args.args[1][0]["data"],"0x00fdd58e"+self.wallet.address[2:].lower().zfill(64)+format(5,"064x"))
    def test_token_input_and_unauthenticated(self):
        headers=self.auth()
        with patch.object(web3,"read",new_callable=AsyncMock) as read:
            endpoint="/beta/web3/tokens/"+ADDRESS
            self.assertEqual(self.client.get(endpoint).status_code,401)
            self.assertEqual(self.client.get(endpoint,params={"standard":"erc1155"},headers=headers).status_code,422)
            self.assertEqual(self.client.get(endpoint,params={"standard":"erc1155","token_id":str(2**256)},headers=headers).status_code,422)
            read.assert_not_awaited()
    def test_unexpected_token_result(self):
        with patch.object(web3,"read",new_callable=AsyncMock,return_value="0x"):
            self.assertEqual(self.client.get("/beta/web3/tokens/"+ADDRESS,headers=self.auth()).status_code,422)
    def test_chain_guard(self):
        with patch.object(web3,"rpc",new_callable=AsyncMock,return_value="0x1") as rpc, patch.object(web3.httpx,"AsyncClient",return_value=AsyncMock()):
            with self.assertRaises(HTTPException) as e:
                asyncio.run(web3.read("eth_getBalance",[ADDRESS,"latest"]))
            self.assertEqual(e.exception.status_code,503)
            rpc.assert_awaited_once()
    def test_rpc_whitelist_and_response(self):
        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request:httpx.Response(200,json={"jsonrpc":"2.0","id":1,"result":"0xaa36a7"}))) as client:
                self.assertEqual(await web3.rpc(client,"eth_chainId",[]),"0xaa36a7")
                with self.assertRaises(RuntimeError):
                    await web3.rpc(client,"eth_sendRawTransaction",[])
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request:httpx.Response(200,json={"jsonrpc":"2.0","id":True,"result":"0x1"}))) as client:
                with self.assertRaises(HTTPException):
                    await web3.rpc(client,"eth_chainId",[])
        asyncio.run(run())
    def test_configured_domain_symmetry(self):
        railway="https://skaycripto-api-staging.up.railway.app"
        custom="https://api.skaycripto.net"
        self.assertEqual(auth.allowed_origins_for(railway),{railway,custom})
        self.assertEqual(auth.allowed_origins_for(custom),{railway,custom})
        self.assertEqual(auth.allowed_origins_for("https://another.example"),{"https://another.example"})

    def test_origin_allowlist(self):
        with patch.object(auth,"ALLOWED_ORIGINS",set(auth.STAGING_ORIGINS)), patch.object(auth,"DEFAULT_ORIGIN","https://skaycripto-api-staging.up.railway.app"):
            self.assertEqual(self.client.post("/auth/nonce",json={"address":self.wallet.address},headers={"Origin":"https://evil.example"}).status_code,403)
            c=self.client.post("/auth/nonce",json={"address":self.wallet.address},headers={"Origin":"https://api.skaycripto.net"}).json()
            self.assertTrue(c["message"].startswith("https://api.skaycripto.net wants"))
            sig="0x"+self.wallet.sign_message(encode_defunct(text=c["message"])).signature.hex().removeprefix("0x")
            p={"nonce":c["nonce"],"message":c["message"],"signature":sig}
            self.assertEqual(self.client.post("/auth/verify",json=p).status_code,401)
            self.assertEqual(self.client.post("/auth/verify",json=p,headers={"Origin":"https://api.skaycripto.net"}).status_code,200)
            self.auth("https://skaycripto-api-staging.up.railway.app")

    def test_json_rpc_read_only(self):
        with patch.object(web3,"read",new_callable=AsyncMock,side_effect=["0xaa36a7","0xaa36a7","0x2a","0x10"]) as read:
            for method, params, expected in (
                ("eth_chainId", [], "0xaa36a7"),
                ("net_version", [], "11155111"),
                ("eth_blockNumber", [], "0x2a"),
                ("eth_getBalance", [ADDRESS,"latest"], "0x10"),
            ):
                r=self.client.post("/beta/web3/rpc",json={"jsonrpc":"2.0","id":"wallet-1","method":method,"params":params})
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.json(),{"jsonrpc":"2.0","id":"wallet-1","result":expected})
            self.assertEqual(read.await_count,4)
    def test_json_rpc_rejects_writes_and_invalid_params(self):
        with patch.object(web3,"read",new_callable=AsyncMock) as read:
            for method,params,code in (
                ("eth_sendRawTransaction",["0x01"],-32601),
                ("eth_sendTransaction",[], -32601),
                ("personal_sign",[], -32601),
                ("eth_call",[], -32601),
                ("eth_getBalance",["invalid","latest"],-32602),
                ("eth_getBlockByNumber",["latest",True],-32602),
            ):
                r=self.client.post("/beta/web3/rpc",json={"jsonrpc":"2.0","id":1,"method":method,"params":params})
                self.assertEqual(r.json()["error"]["code"],code)
            self.assertEqual(self.client.post("/beta/web3/rpc",json=[]).json()["error"]["code"],-32600)
            self.assertEqual(self.client.post("/beta/web3/rpc",json={"jsonrpc":"2.0","id":True,"method":"eth_chainId"}).json()["error"]["code"],-32600)
            read.assert_not_awaited()
    def test_json_rpc_wrong_chain_and_upstream_failure(self):
        body={"jsonrpc":"2.0","id":1,"method":"eth_chainId"}
        for failure in ("0x1", HTTPException(502,"private upstream URL must not leak")):
            with patch.object(web3,"read",new_callable=AsyncMock,side_effect=[failure]):
                r=self.client.post("/beta/web3/rpc",json=body)
                self.assertEqual(r.json()["error"]["code"],-32000)
                self.assertNotIn("private upstream",r.text)
    def test_json_rpc_cors(self):
        r=self.client.options("/beta/web3/rpc",headers={"Origin":"https://example.org","Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"content-type"})
        self.assertEqual(r.status_code,204)
        self.assertEqual(r.headers["access-control-allow-origin"],"*")

if __name__=="__main__":
    unittest.main()
