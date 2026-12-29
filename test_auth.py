import unittest
from fastapi.testclient import TestClient
from eth_account import Account
from eth_account.messages import encode_defunct
from app import app, lock, sessions, challenges

class AuthTests(unittest.TestCase):
    def setUp(self):
        with lock:
            sessions.clear()
            challenges.clear()
        self.client = TestClient(app)
        self.wallet = Account.create()

    def challenge(self):
        return self.client.post("/auth/nonce", json={"address": self.wallet.address}).json()

    def payload(self, challenge, wallet=None):
        message = challenge["message"]
        signature = (wallet or self.wallet).sign_message(encode_defunct(text=message)).signature.hex()
        return {"nonce": challenge["nonce"], "message": message, "signature": "0x" + signature.removeprefix("0x")}

    def test_health(self):
        self.assertEqual(self.client.get("/health").json()["status"], "ok")

    def test_login_replay_logout(self):
        payload = self.payload(self.challenge())
        result = self.client.post("/auth/verify", json=payload)
        self.assertEqual(result.status_code, 200)
        headers = {"Authorization": "Bearer " + result.json()["access_token"]}
        self.assertEqual(self.client.get("/auth/me", headers=headers).json()["address"], self.wallet.address)
        self.assertEqual(self.client.post("/auth/verify", json=payload).status_code, 401)
        self.assertEqual(self.client.post("/auth/logout", headers=headers).status_code, 204)
        self.assertEqual(self.client.get("/auth/me", headers=headers).status_code, 401)

    def test_wrong_signer_and_tampering(self):
        challenge = self.challenge()
        self.assertEqual(self.client.post("/auth/verify", json=self.payload(challenge, Account.create())).status_code, 401)
        payload = self.payload(challenge)
        payload["message"] = payload["message"].replace("11155111", "1")
        self.assertEqual(self.client.post("/auth/verify", json=payload).status_code, 401)

    def test_expired_and_anonymous(self):
        challenge = self.challenge()
        with lock:
            challenges[challenge["nonce"]]["expires"] = 0
        self.assertEqual(self.client.post("/auth/verify", json=self.payload(challenge)).status_code, 401)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)

if __name__ == "__main__":
    unittest.main()

