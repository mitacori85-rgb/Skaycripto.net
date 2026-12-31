import json
import os
import unittest
from unittest.mock import patch
import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
import claude_gateway as claude

class ClaudeGatewayTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID":"1"*32,
            "CLOUDFLARE_AI_GATEWAY_ID":"skaycripto-ai-gateway-beta",
            "CLOUDFLARE_AI_GATEWAY_TOKEN":"fake-gateway-token", "ANTHROPIC_API_KEY":"fake-provider-key",
            "AI_MOCK_MODE":"false", "SKAY_AI_ADMIN_KEY":"a"*32, "SKAY_CLAUDE_ENABLED":"false"}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.counter = patch.object(claude, "_calls", 0)
        self.counter.start()
        self.addCleanup(self.counter.stop)
        self.requests = []
        self.status = 200
        self.payload = {"type":"message","content":[{"type":"text","text":"Demo"}]}
        def handler(request):
            self.requests.append(request)
            return httpx.Response(self.status, json=self.payload)
        self.transport = httpx.MockTransport(handler)
        original = httpx.AsyncClient
        self.mock = patch.object(claude.httpx, "AsyncClient",
            side_effect=lambda **kw: original(transport=self.transport, **kw))
        self.mock.start()
        self.addCleanup(self.mock.stop)
        app = FastAPI()
        app.include_router(claude.router)
        self.client = TestClient(app)
        self.headers = {"X-Skay-AI-Key":"a"*32}
        self.body = {"prompt":"Explain Sepolia"}

    def ask(self):
        return self.client.post("/ai/claude/chat", json=self.body, headers=self.headers)

    def enable(self):
        os.environ["SKAY_CLAUDE_ENABLED"] = "true"

    def test_status_no_network_or_secrets(self):
        r = self.client.get("/ai/claude/status")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["configured"])
        self.assertIsNone(r.json()["connected"])
        self.assertFalse(r.json()["inference_enabled"])
        self.assertNotIn("fake-", r.text)
        self.assertEqual(self.requests, [])

    def test_disabled(self):
        self.assertEqual(self.ask().status_code,503)
        self.assertEqual(self.requests, [])

    def test_wrong_admin_key(self):
        self.enable()
        r = self.client.post("/ai/claude/chat", json=self.body)
        self.assertEqual(r.status_code,401)
        self.assertEqual(self.requests, [])

    def test_mock_default_without_provider_credentials(self):
        del os.environ["AI_MOCK_MODE"]
        del os.environ["ANTHROPIC_API_KEY"]
        self.enable()
        r = self.ask()
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["simulated"])
        self.assertFalse(self.client.get("/ai/claude/status").json()["inference_enabled"])
        self.assertEqual(self.requests, [])

    def test_gateway_alias_conflict(self):
        self.enable()
        os.environ["AI_GATEWAY_ID"] = "wrong"
        self.assertEqual(self.ask().status_code, 503)
        self.assertEqual(self.requests, [])

    def test_missing_provider_key(self):
        self.enable()
        del os.environ["ANTHROPIC_API_KEY"]
        self.assertEqual(self.ask().status_code,503)
        self.assertEqual(self.requests, [])

    def test_invalid_account_or_gateway(self):
        self.enable()
        os.environ["CLOUDFLARE_ACCOUNT_ID"] = "bad/path"
        self.assertEqual(self.ask().status_code,503)
        os.environ["CLOUDFLARE_ACCOUNT_ID"] = "1"*32
        os.environ["CLOUDFLARE_AI_GATEWAY_ID"] = "wrong"
        self.assertEqual(self.ask().status_code,503)
        self.assertEqual(self.requests, [])

    def test_actual_http_shape_mocked(self):
        self.enable()
        r = self.ask()
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["response"],"Demo")
        req = self.requests[0]
        self.assertEqual(str(req.url), f"https://gateway.ai.cloudflare.com/v1/{'1'*32}/skaycripto-ai-gateway-beta/anthropic/v1/messages")
        self.assertEqual(req.headers["x-api-key"],"fake-provider-key")
        self.assertEqual(req.headers["cf-aig-authorization"],"Bearer fake-gateway-token")
        self.assertEqual(req.headers["anthropic-version"],"2023-06-01")
        self.assertNotIn("authorization",req.headers)
        self.assertNotIn("x-skay-ai-key",req.headers)
        body = json.loads(req.content)
        self.assertEqual(body["model"],claude.MODEL)
        self.assertEqual(body["max_tokens"],128)
        self.assertFalse(body["stream"])

    def test_budget_no_retry(self):
        self.enable()
        for _ in range(claude.MAX_CALLS):
            self.assertEqual(self.ask().status_code,200)
        self.assertEqual(self.ask().status_code,429)
        self.assertEqual(len(self.requests),claude.MAX_CALLS)

    def test_provider_denies_no_secret_leak(self):
        self.enable()
        self.status = 403
        self.payload = {"error":"fake-provider-key"}
        r = self.ask()
        self.assertEqual(r.status_code,502)
        self.assertNotIn("fake-provider-key",r.text)
        self.assertEqual(len(self.requests),1)

    def test_upstream_rate_limit(self):
        self.enable()
        self.status = 429
        self.assertEqual(self.ask().status_code,503)
        self.assertEqual(len(self.requests),1)

    def test_invalid_payload(self):
        self.enable()
        self.payload = {"type":"message","content":[]}
        self.assertEqual(self.ask().status_code,502)
    
    def test_oversized_payload(self):
        self.enable()
        self.payload = {"type":"message","content":[{"type":"text","text":"x"*70000}]}
        self.assertEqual(self.ask().status_code,502)

    def test_prompt_size_and_extra_model(self):
        self.enable()
        for body in ({"prompt":"x"*1001},{"prompt":"hi","model":"other"}):
            self.assertEqual(self.client.post("/ai/claude/chat",json=body,headers=self.headers).status_code,422)
        self.assertEqual(self.requests, [])

if __name__ == "__main__":
    unittest.main()
