import os
import unittest
from unittest.mock import AsyncMock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import workers_ai as ai

class WorkersAITests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID":"1"*32,
            "CLOUDFLARE_API_TOKEN":"fake-test-token", "SKAY_AI_ADMIN_KEY":"a"*32,
            "SKAY_AI_ENABLED":"false"}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.counter = patch.object(ai, "_calls", 0)
        self.counter.start()
        self.addCleanup(self.counter.stop)
        self.mock = patch.object(ai, "fetch", new_callable=AsyncMock)
        self.upstream = self.mock.start()
        self.addCleanup(self.mock.stop)
        self.upstream.return_value = {"success":True,"result":{"response":"demo"}}
        app = FastAPI()
        app.include_router(ai.router)
        self.client = TestClient(app)
        self.headers = {"X-Skay-AI-Key":"a"*32}
        self.body = {"prompt":"Explain Sepolia"}

    def test_status_no_upstream_or_secrets(self):
        result = self.client.get("/ai/status")
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["inference_enabled"])
        self.assertIsNone(result.json()["connected"])
        self.assertNotIn("fake-test-token", result.text)
        self.upstream.assert_not_awaited()

    def test_unauthorized(self):
        self.assertEqual(self.client.post("/ai/chat", json=self.body).status_code, 401)
        self.upstream.assert_not_awaited()

    def test_disabled_all_inference_routes(self):
        for path in ("chat","security","blockchain"):
            self.assertEqual(self.client.post("/ai/"+path, headers=self.headers, json=self.body).status_code, 503)
        self.upstream.assert_not_awaited()

    def test_permissions_read_only(self):
        result = self.client.get("/ai/permissions", headers=self.headers)
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["inference_permission_verified"])
        self.upstream.assert_awaited_once_with("GET","models/search")

    def test_missing_configuration(self):
        del os.environ["CLOUDFLARE_API_TOKEN"]
        self.assertEqual(self.client.get("/ai/permissions", headers=self.headers).status_code, 503)
        self.upstream.assert_not_awaited()

    def test_invalid_prompt(self):
        self.assertEqual(self.client.post("/ai/chat", headers=self.headers, json={"prompt":"x"*1001}).status_code, 422)
        self.upstream.assert_not_awaited()

    def test_budget_and_fixed_model(self):
        os.environ["SKAY_AI_ENABLED"] = "true"
        for _ in range(ai.MAX_CALLS):
            self.assertEqual(self.client.post("/ai/chat", headers=self.headers, json=self.body).status_code, 200)
        self.assertEqual(self.client.post("/ai/chat", headers=self.headers, json=self.body).status_code, 429)
        self.assertEqual(self.upstream.await_count, ai.MAX_CALLS)
        args, kwargs = self.upstream.await_args
        self.assertEqual(args, ("POST","run/"+ai.MODEL))
        self.assertEqual(kwargs["json"]["max_tokens"],128)
        self.assertFalse(kwargs["json"]["stream"])

    def test_malformed_response(self):
        os.environ["SKAY_AI_ENABLED"] = "true"
        self.upstream.return_value = {"success":True,"result":{}}
        self.assertEqual(self.client.post("/ai/chat", headers=self.headers, json=self.body).status_code, 502)

if __name__ == "__main__":
    unittest.main()
