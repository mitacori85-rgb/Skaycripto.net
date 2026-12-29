import tempfile, secrets, unittest, json
from pathlib import Path
import httpx
from fastapi.testclient import TestClient
from api import create_app,RPC
from setup_demo import create_demo
from eth_account import Account
from eth_account.messages import encode_defunct
class PublicTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        create_demo(self.tmp.name,"skay_test_"+secrets.token_urlsafe(32),11155111)
        self.path=Path(self.tmp.name)/"config.json"
    def tearDown(self):self.tmp.cleanup()
    def test_dashboard_and_cached_status(self):
        calls=[]
        def handle(req):
            method=json.loads(req.content)["method"];calls.append(method)
            return httpx.Response(200,json={"jsonrpc":"2.0","id":1,"result":{"eth_chainId":"0xaa36a7","eth_blockNumber":"0x10"}[method]})
        with TestClient(create_app(self.path,rpc=RPC("https://rpc.example",httpx.MockTransport(handle)))) as c:
            page=c.get("/")
            self.assertEqual(page.status_code,200)
            self.assertIn("Conecta tu MetaMask",page.text)
            self.assertIn("Content-Security-Policy",page.headers)
            self.assertEqual(c.get("/public/status.js").status_code,200)
            for _ in range(2):
                r=c.get("/v1/public/status").json()
                self.assertTrue(r["connected"]);self.assertEqual(r["block_number"],16)
                self.assertNotIn("account",r);self.assertNotIn("rpc_url",r)
            self.assertEqual(calls,["eth_chainId","eth_blockNumber"])
    def test_wrong_network(self):
        with TestClient(create_app(self.path,rpc=RPC("https://rpc.example",httpx.MockTransport(lambda req:httpx.Response(200,json={"jsonrpc":"2.0","id":1,"result":"0x1"}))))) as c:
            self.assertFalse(c.get("/v1/public/status").json()["connected"])
    def test_logout_revokes_session(self):
        w=Account.create()
        with TestClient(create_app(self.path)) as c:
            ch=c.post("/v1/siwe/challenge",json={"address":w.address}).json()
            sig="0x"+w.sign_message(encode_defunct(text=ch["message"])).signature.hex().removeprefix("0x")
            token=c.post("/v1/siwe/verify",json={"nonce":ch["nonce"],"signature":sig}).json()["access_token"]
            h={"Authorization":"Bearer "+token}
            self.assertEqual(c.get("/v1/siwe/me",headers=h).status_code,200)
            self.assertEqual(c.post("/v1/siwe/logout",json={},headers=h).status_code,200)
            self.assertEqual(c.get("/v1/siwe/me",headers=h).status_code,401)
