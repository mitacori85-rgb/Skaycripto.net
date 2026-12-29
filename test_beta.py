import unittest
from fastapi.testclient import TestClient
from eth_account import Account
from eth_account.messages import encode_defunct
from beta import app

class BetaTests(unittest.TestCase):
    def setUp(self): self.client=TestClient(app)
    def test_public(self):
        r=self.client.get("/")
        self.assertEqual(r.status_code,200)
        self.assertIn("Colecciones de mercado",r.text)
        self.assertIn("frame-ancestors",r.headers["content-security-policy"])
        r=self.client.get("/beta/collections").json()
        self.assertFalse(r["market_data"])
        self.assertEqual(len(r["collections"]),4)
    def test_shield(self):
        d=self.client.get("/beta/shield").json()
        self.assertTrue(d["valid"] and d["tamper_rejected"] and d["replay_rejected"])
        self.assertFalse(d["broadcast"] or d["real_funds"])
    def test_auth(self):
        w=Account.create()
        c=self.client.post("/auth/nonce",json={"address":w.address}).json()
        sig=w.sign_message(encode_defunct(text=c["message"])).signature.hex()
        payload={"nonce":c["nonce"],"message":c["message"],"signature":"0x"+sig.removeprefix("0x")}
        r=self.client.post("/auth/verify",json=payload)
        self.assertEqual(r.status_code,200)
        h={"Authorization":"Bearer "+r.json()["access_token"]}
        self.assertEqual(self.client.get("/auth/me",headers=h).json()["address"],w.address)
        self.assertEqual(self.client.post("/auth/verify",json=payload).status_code,401)
        self.assertEqual(self.client.post("/auth/logout",headers=h).status_code,204)
        self.assertEqual(self.client.get("/auth/me",headers=h).status_code,401)
    def test_invalid(self):
        self.assertEqual(self.client.get("/auth/me").status_code,401)
        self.assertEqual(self.client.post("/auth/nonce",json={"address":"x"*9000}).status_code,413)
        self.assertEqual(self.client.post("/auth/nonce",json={"address":"bad"}).status_code,422)
if __name__=="__main__": unittest.main()
