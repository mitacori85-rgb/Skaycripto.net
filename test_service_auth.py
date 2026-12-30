"""Offline tests of the standalone service Bearer router (no network or keys)."""
import os
import secrets
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from service_auth import service_router, skayscan_router

async def network():
    return {"chain_id":11155111,"read_only":True}
async def wallet():
    return {"balance_wei":"42","ownership_verified":False}
def collections():
    return {"mode":"simulation","market_data":False}

class ServiceAuthTests(unittest.TestCase):
    def setUp(self):
        self.token="sky_beta_"+secrets.token_urlsafe(32)
        self.deadline=(datetime.now(timezone.utc)+timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.env=patch.dict(os.environ, {"SKAYCRIPTO_API_TOKEN":self.token,
                                         "SKAYCRIPTO_API_TOKEN_EXPIRES_AT":self.deadline})
        self.env.start()
        self.addCleanup(self.env.stop)
        app=FastAPI()
        app.include_router(service_router(network,wallet,collections))
        self.probe=AsyncMock(return_value={"provider":"etherscan-v2","chain_id":11155111,"state":"connected","block_number":42,"read_only":True})
        app.include_router(skayscan_router(network,lambda:{"mode":"experimental-off-chain","broadcast":False,"real_funds":False},self.probe))
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        self.headers={"Authorization":"Bearer "+self.token}

    def test_valid_read_routes(self):
        for endpoint in ("status","network","wallet","collections"):
            self.assertEqual(self.client.get("/v1/service/"+endpoint,headers=self.headers).status_code,200)
        self.assertTrue(self.client.get("/v1/service/status",headers=self.headers).json()["read_only"])

    def test_missing_wrong_and_session_token(self):
        for value in (None,"Bearer sky_beta_"+"A"*43,"Basic "+self.token,
                      "Bearer "+secrets.token_urlsafe(32)):
            headers={} if value is None else {"Authorization":value}
            response=self.client.get("/v1/service/status",headers=headers)
            self.assertEqual(response.status_code,401)
            self.assertEqual(response.headers["WWW-Authenticate"],"Bearer")

    def test_disabled_when_unconfigured(self):
        with patch.dict(os.environ,{"SKAYCRIPTO_API_TOKEN":""}):
            self.assertEqual(self.client.get("/v1/service/status",headers=self.headers).status_code,401)

    def test_duplicate_header(self):
        response=self.client.get("/v1/service/status",headers=[("Authorization","Bearer "+self.token),
                                                               ("Authorization","Bearer "+self.token)])
        self.assertEqual(response.status_code,401)

    def test_no_writes_or_privilege_escalation(self):
        for method in ("POST","PUT","PATCH","DELETE"):
            self.assertEqual(self.client.request(method,"/v1/service/wallet",headers=self.headers).status_code,405)
        self.assertEqual(self.client.post("/v1/service/send",headers=self.headers).status_code,404)
        self.assertFalse(self.client.get("/v1/service/status",headers=self.headers).json()["wallet_identity_verified"])

    def test_expired_token_denied(self):
        deadline=(datetime.now(timezone.utc)-timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with patch.dict(os.environ, {"SKAYCRIPTO_API_TOKEN_EXPIRES_AT":deadline}):
            response=self.client.get("/v1/service/status",headers=self.headers)
            self.assertEqual(response.status_code,401)
            self.assertEqual(response.headers["WWW-Authenticate"],"Bearer")

    def test_missing_or_malformed_expiry_denied(self):
        for value in ("", "not-a-date", "2099-02-30T00:00:00Z", "2099-01-01T00:00:00"):
            with patch.dict(os.environ, {"SKAYCRIPTO_API_TOKEN_EXPIRES_AT":value}):
                self.assertEqual(self.client.get("/v1/service/status",headers=self.headers).status_code,401)

    def test_rotation_revokes_old_token(self):
        new="sky_beta_"+secrets.token_urlsafe(32)
        with patch.dict(os.environ, {"SKAYCRIPTO_API_TOKEN":new}):
            self.assertEqual(self.client.get("/v1/service/status",headers=self.headers).status_code,401)
            response=self.client.get("/v1/service/status",headers={"Authorization":"Bearer "+new})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()["expires_at"],self.deadline)

    def test_swagger(self):
        schema=self.client.get("/openapi.json").json()
        self.assertEqual(schema["components"]["securitySchemes"]["SkaycriptoServiceBearer"]["scheme"],"bearer")

if __name__=="__main__":
    unittest.main(verbosity=2)
