import unittest
from unittest.mock import patch

from eth_account import Account
from eth_account.messages import encode_defunct, encode_typed_data
from fastapi.testclient import TestClient

from beta import app
import x402_sim


class X402SimulationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.wallet = Account.create()
        self.headers = self.login(self.wallet)
        with x402_sim._lock:
            x402_sim._pending.clear()

    def login(self, wallet):
        c = self.client.post("/auth/nonce", json={"address": wallet.address}).json()
        sig = "0x" + wallet.sign_message(encode_defunct(text=c["message"])).signature.hex().removeprefix("0x")
        d = self.client.post("/auth/verify", json={"nonce": c["nonce"], "message": c["message"], "signature": sig})
        self.assertEqual(d.status_code, 200)
        return {"Authorization": "Bearer " + d.json()["access_token"]}

    def issue(self):
        r = self.client.post("/beta/x402/challenge", json={}, headers=self.headers)
        self.assertEqual(r.status_code, 402)
        return r.json()

    def proof(self, challenge, wallet=None, alteration=False):
        data = challenge["typed_data"]
        if alteration:
            data["message"]["demoUnits"] = "1000001"
        sig = (wallet or self.wallet).sign_message(encode_typed_data(full_message=data)).signature.hex()
        return {"nonce": challenge["nonce"], "signature": "0x" + sig.removeprefix("0x")}

    def verify(self, proof, headers=None):
        return self.client.post("/beta/x402/verify", json=proof, headers=headers or self.headers)

    def test_status(self):
        r = self.client.get("/beta/x402/status").json()
        self.assertEqual(r["network"], "eip155:11155111")
        for k in ("real_funds", "broadcast_enabled", "settlement_enabled", "x402_wire_compatible"):
            self.assertFalse(r[k])

    def test_valid_then_replay(self):
        c = self.issue()
        p = self.proof(c)
        self.assertEqual(c["typed_data"]["primaryType"], "SkaycriptoSimulation")
        r = self.verify(p)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["verified"])
        self.assertFalse(r.json()["paid"])
        self.assertFalse(r.json()["settled"])
        self.assertIsNone(r.json()["transaction_hash"])
        self.assertEqual(self.verify(p).status_code, 401)

    def test_wrong_signer(self):
        p = self.proof(self.issue(), Account.create())
        self.assertEqual(self.verify(p).status_code, 401)

    def test_tampering(self):
        p = self.proof(self.issue(), alteration=True)
        self.assertEqual(self.verify(p).status_code, 401)

    def test_wrong_chain_signature(self):
        c = self.issue()
        c["typed_data"]["domain"]["chainId"] = 56
        self.assertEqual(self.verify(self.proof(c)).status_code, 401)

    def test_expiration(self):
        c = self.issue()
        p = self.proof(c)
        with patch("x402_sim.time.time", return_value=c["expires_at"]):
            self.assertEqual(self.verify(p).status_code, 401)

    def test_wrong_session(self):
        c = self.issue()
        other = self.login(Account.create())
        p = self.proof(c)
        self.assertEqual(self.verify(p, other).status_code, 401)
        self.assertEqual(self.verify(p).status_code, 200)

    def test_unauthenticated_and_wrong_origin(self):
        self.assertEqual(self.client.post("/beta/x402/challenge", json={}).status_code, 401)
        self.assertEqual(self.client.post("/beta/x402/challenge", json={}, headers={**self.headers,"Origin":"https://example.invalid"}).status_code, 403)

    def test_reject_extra_fields(self):
        r = self.client.post("/beta/x402/challenge", json={"network":"eip155:56"}, headers=self.headers)
        self.assertEqual(r.status_code, 422)
        p = self.proof(self.issue())
        self.assertEqual(self.verify({**p,"settle":True}).status_code, 422)

    def test_replacement(self):
        old = self.proof(self.issue())
        self.issue()
        self.assertEqual(self.verify(old).status_code, 401)

    def test_attempt_limit(self):
        c = self.issue()
        bad = self.proof(c, Account.create())
        for _ in range(3):
            self.assertEqual(self.verify(bad).status_code, 401)
        self.assertEqual(self.verify(self.proof(c)).status_code, 401)
