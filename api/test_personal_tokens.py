import json,secrets,tempfile,unittest
from pathlib import Path
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient
from setup_demo import create_demo
from api import create_app

class PersonalTokensTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.owner,self.other=Account.create(),Account.create()
        self.key="skay_test_"+secrets.token_urlsafe(32)
        _,self.fixture=create_demo(self.tmp.name,self.key,11155111,self.owner.address)
        self.client=TestClient(create_app(Path(self.tmp.name)/"config.json"))
    def tearDown(self):
        self.client.close();self.tmp.cleanup()
    def login(self,wallet):
        c=self.client.post("/v1/siwe/challenge",json={"address":wallet.address}).json()
        sig="0x"+wallet.sign_message(encode_defunct(text=c["message"])).signature.hex().removeprefix("0x")
        r=self.client.post("/v1/siwe/verify",json={"nonce":c["nonce"],"signature":sig})
        self.assertEqual(r.status_code,200)
        return {"Authorization":"Bearer "+r.json()["access_token"]}
    def test_personal_owner(self):
        h=self.login(self.owner)
        self.assertEqual(self.client.get("/v1/status",headers=h).status_code,200)
        self.assertEqual(self.client.get("/v1/wallet",headers=h).status_code,503) # no RPC locally, auth accepted
    def test_nonowner_denied(self):
        h=self.login(self.other)
        self.assertEqual(self.client.get("/v1/siwe/me",headers=h).status_code,200)
        self.assertEqual(self.client.get("/v1/status",headers=h).status_code,401)
    def test_bearer_limited_to_read(self):
        h=self.login(self.owner)
        self.assertEqual(self.client.post("/v1/shield/verify",headers=h,json=self.fixture).status_code,401)
        self.assertEqual(self.client.get("/v1/shield/public-key",headers=h).status_code,401)
    def test_logout_revokes_personal_token(self):
        h=self.login(self.owner)
        self.assertEqual(self.client.post("/v1/siwe/logout",headers=h,json={}).status_code,200)
        self.assertEqual(self.client.get("/v1/status",headers=h).status_code,401)
    def test_old_api_key_still_works(self):
        self.assertTrue(self.client.post("/v1/verify",headers={"X-API-Key":self.key},json=self.fixture).json()["valid"])
    def test_bad_bearer(self):
        self.assertEqual(self.client.get("/v1/status",headers={"Authorization":"Bearer "+"a"*43}).status_code,401)
    def test_static_page_and_artifact(self):
        p=self.client.get("/tokens");self.assertEqual(p.status_code,200);self.assertIn("Content-Security-Policy",p.headers)
        artifact=self.client.get("/public/sky-artifact.json").json()
        self.assertEqual(artifact["chainId"],11155111);self.assertTrue(artifact["bytecode"].startswith("0x"))

if __name__=="__main__":unittest.main()
