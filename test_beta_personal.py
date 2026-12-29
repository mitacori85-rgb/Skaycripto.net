import json, os, unittest
from unittest.mock import patch, AsyncMock
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient
from beta import app
from app import lock, sessions, challenges
import web3_read

class Personal(unittest.TestCase):
    def setUp(self):
        app.middleware_stack=None
        with lock:
            sessions.clear();challenges.clear()
        self.owner=Account.create()
        self.config=patch.dict(os.environ,{"SKAY_CONFIG_JSON":json.dumps({"chain_id":11155111,"watch_address":self.owner.address})})
        self.config.start()
        self.client=TestClient(app)
    def tearDown(self):
        self.config.stop();self.client.close()
    def login(self,wallet):
        r=self.client.post("/auth/nonce",json={"address":wallet.address})
        self.assertEqual(r.status_code,200)
        c=r.json()
        sig="0x"+wallet.sign_message(encode_defunct(text=c["message"])).signature.hex().removeprefix("0x")
        r=self.client.post("/auth/verify",json={"nonce":c["nonce"],"message":c["message"],"signature":sig})
        self.assertEqual(r.status_code,200)
        return {"Authorization":"Bearer "+r.json()["access_token"]}
    def test_owner_access_revoke(self):
        h=self.login(self.owner)
        r=self.client.get("/v1/personal/status",headers=h)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["address"],self.owner.address)
        self.assertTrue(r.json()["read_only"])
        self.assertEqual(self.client.post("/auth/logout",headers=h).status_code,204)
        self.assertEqual(self.client.get("/v1/personal/status",headers=h).status_code,401)
    def test_personal_wallet_read_only(self):
        h=self.login(self.owner)
        with patch.object(web3_read,"read",new_callable=AsyncMock,side_effect=["0x2a","0x1"]) as read:
            r=self.client.get("/v1/personal/wallet",headers=h)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["address"],self.owner.address)
            self.assertEqual(r.json()["balance_wei"],"42")
            self.assertEqual(read.await_args_list[0].args,("eth_getBalance",[self.owner.address,"latest"]))
    def test_other_wallet_cannot_use_personal(self):
        h=self.login(Account.create())
        self.assertEqual(self.client.get("/auth/me",headers=h).status_code,200)
        self.assertEqual(self.client.get("/v1/personal/status",headers=h).status_code,403)
        self.assertEqual(self.client.get("/v1/personal/wallet",headers=h).status_code,403)
    def test_anon(self):
        self.assertEqual(self.client.get("/v1/personal/status").status_code,401)
    def test_missing_configuration_fails_closed(self):
        h=self.login(self.owner)
        with patch.dict(os.environ,{"SKAY_CONFIG_JSON":"{}"}):
            self.assertEqual(self.client.get("/v1/personal/status",headers=h).status_code,403)
    def test_token_page(self):
        r=self.client.get("/tokens")
        self.assertEqual(r.status_code,200)
        self.assertIn("1,000,000 SKY",r.text)
        self.assertIn("frame-ancestors",r.headers["content-security-policy"])
        c=self.client.get("/public/sky-artifact.json").json()
        self.assertEqual(c["chainId"],11155111)
        self.assertTrue(c["bytecode"].startswith("0x"))
        self.assertEqual(self.client.get("/public/tokens.js").status_code,200)
        self.assertEqual(self.client.get("/public/status.css").status_code,200)
if __name__=="__main__": unittest.main()
