import hashlib
import hmac
import json
import time
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sochain_webhook import router, seen


class WebhookTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        self.env = patch.dict("os.environ", {"SOCHAIN_WEBHOOK_SECRET": "fixture-secret"})
        self.env.start()
        self.addCleanup(self.env.stop)
        seen.clear()
        self.event = {"id": "evt_test", "type": "address.transaction", "network": "BTCTEST",
                      "created": 1798607392, "data": {"address": "tb1qkstw0c7vqlj5f3l89rfekn2vph0gnpvcpakts6",
                      "hash": "a" * 64, "confirmations": 0, "value_received": "0.00300000",
                      "value_sent": "0.00000000", "balance_change": "0.00300000"}}

    def send(self, event=None, age=0, secret="fixture-secret", tamper=False):
        event = self.event if event is None else event
        raw = json.dumps(event).encode()
        timestamp = str(int(time.time()) - age)
        signature = hmac.new(secret.encode(), timestamp.encode()+b"." + raw, hashlib.sha256).hexdigest()
        return self.client.post("/hooks/sochain", content=raw + (b" " if tamper else b""),
                                headers={"SoChain-Event": event["type"],
                                         "SoChain-Signature": f"t={timestamp},v1={signature}"})

    def test_accept_and_deduplicate(self):
        first = self.send()
        self.assertEqual(first.status_code, 200)
        self.assertFalse(first.json()["duplicate"])
        self.assertFalse(first.json()["settlement"])
        self.assertTrue(self.send().json()["duplicate"])

    def test_invalid_signature(self):
        self.assertEqual(self.send(secret="wrong").status_code, 401)
        self.assertEqual(self.send(tamper=True).status_code, 401)

    def test_stale_and_future_signature(self):
        self.assertEqual(self.send(age=301).status_code, 401)
        self.assertEqual(self.send(age=-301).status_code, 401)

    def test_mainnet_rejected(self):
        self.event["network"] = "BTC"
        self.assertEqual(self.send().status_code, 422)

    def test_challenge(self):
        event = {"type": "webhook.verify", "data": {"challenge": "fixture-challenge"}}
        self.assertEqual(self.send(event).json(), {"challenge": "fixture-challenge"})

    def test_disabled(self):
        with patch.dict("os.environ", {"SOCHAIN_WEBHOOK_SECRET": ""}):
            self.assertEqual(self.send().status_code, 503)

    def test_invalid_amount(self):
        self.event["data"]["value_received"] = "nan"
        self.assertEqual(self.send().status_code, 422)

    def test_unsigned(self):
        self.assertEqual(self.client.post("/hooks/sochain", json=self.event).status_code, 401)


if __name__ == "__main__":
    unittest.main()
