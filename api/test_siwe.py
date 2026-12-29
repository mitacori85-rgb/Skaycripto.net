import tempfile
import secrets
import unittest
from pathlib import Path
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient
from api import create_app
from setup_demo import create_demo

class SiweTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        create_demo(self.tmp.name, "skay_test_"+secrets.token_urlsafe(32),11155111)
        self.c=TestClient(create_app(Path(self.tmp.name)/"config.json"))
        self.wallet=Account.create()
    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()
    def challenge(self):
        return self.c.post("/v1/siwe/challenge",json={"address":self.wallet.address}).json()
    def sign(self, message, wallet=None):
        return "0x"+(wallet or self.wallet).sign_message(encode_defunct(text=message)).signature.hex().removeprefix("0x")
    def test_login_replay_and_session(self):
        ch=self.challenge()
        self.assertIn("Chain ID: 11155111",ch["message"])
        proof={"nonce":ch["nonce"],"signature":self.sign(ch["message"])}
        r=self.c.post("/v1/siwe/verify",json=proof)
        self.assertEqual(r.status_code,200)
        self.assertEqual(self.c.get("/v1/siwe/me",headers={"Authorization":"Bearer "+r.json()["access_token"]}).json()["address"],self.wallet.address)
        self.assertEqual(self.c.post("/v1/siwe/verify",json=proof).status_code,401)
        self.assertEqual(self.c.get("/v1/siwe/me").status_code,401)
    def test_wrong_signer(self):
        ch=self.challenge()
        self.assertEqual(self.c.post("/v1/siwe/verify",json={"nonce":ch["nonce"],"signature":self.sign(ch["message"],Account.create())}).status_code,401)
    def test_modified_message(self):
        ch=self.challenge()
        self.assertEqual(self.c.post("/v1/siwe/verify",json={"nonce":ch["nonce"],"signature":self.sign(ch["message"].replace("11155111","1"))}).status_code,401)
