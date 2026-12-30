import os
import tempfile
import unittest
from unittest.mock import patch
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
from app import app, sessions, challenges
import bounty
app.include_router(bounty.router)

class BountyTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"SKAY_BOUNTY_MODE":"demo","SKAY_BOUNTY_REVIEWERS":""})
        self.env.start()
        bounty._store = None
        sessions.clear(); challenges.clear()
        self.client = TestClient(app)
        self.a = Account.create(); self.b = Account.create()
        self.h = self.login(self.a); self.other = self.login(self.b)
        self.data = {"component":"quantum-shield","severity":"low","title":bounty.DEMO_TITLE,"details":bounty.DEMO_DETAILS}
    def tearDown(self):
        self.client.close()
        if bounty._store: bounty._store.db.close()
        bounty._store = None
        self.env.stop()
    def login(self, account):
        challenge = self.client.post("/auth/nonce",json={"address":account.address}).json()
        sig = account.sign_message(encode_defunct(text=challenge["message"])).signature.hex()
        response = self.client.post("/auth/verify",json={"nonce":challenge["nonce"],"message":challenge["message"],"signature":"0x"+sig.removeprefix("0x")})
        self.assertEqual(response.status_code,200)
        return {"Authorization":"Bearer "+response.json()["access_token"]}
    def create(self):
        r = self.client.post("/beta/bounty/reports",json=self.data,headers=self.h)
        self.assertEqual(r.status_code,201)
        return r.json()["id"]
    def test_privacy(self):
        report = self.create(); path="/beta/bounty/reports/"+report
        self.assertEqual(self.client.get(path,headers=self.h).status_code,200)
        self.assertEqual(self.client.get(path,headers=self.other).status_code,404)
        self.assertEqual(self.client.get("/beta/bounty/reports",headers=self.other).json()["reports"],[])
        self.assertEqual(self.client.get(path).status_code,401)
        self.assertEqual(self.client.get(path,headers={"Authorization":"Bearer invalid"}).status_code,401)
        self.assertEqual(self.client.get(path,headers={**self.h,"Origin":"https://invalid.example"}).status_code,403)
    def test_report_demo_and_no_funds(self):
        status=self.client.get("/beta/bounty/status").json()
        self.assertFalse(status["real_funds"]);self.assertFalse(status["broadcast"]);self.assertEqual(status["chain_id"],11155111)
        self.assertEqual(self.client.post("/beta/bounty/reports",headers=self.h,json={**self.data,"details":"No se debe guardar texto real aquí"}).status_code,403)
        self.create()
        raw=bounty._store.db.execute("SELECT payload FROM reports").fetchone()[0]
        self.assertNotIn(bounty.DEMO_DETAILS.encode(),raw)
    def test_review(self):
        report=self.create();path="/beta/bounty/reports/"+report+"/review"
        self.assertEqual(self.client.post(path,json={"status":"triaged"},headers=self.other).status_code,403)
        with patch.dict(os.environ,{"SKAY_BOUNTY_REVIEWERS":self.b.address}):
            self.assertEqual(self.client.post(path,json={"status":"resolved"},headers=self.other).status_code,409)
            self.assertEqual(self.client.post(path,json={"status":"triaged"},headers=self.other).status_code,200)
            self.assertEqual(self.client.post(path,json={"status":"resolved"},headers=self.other).status_code,200)
    def test_logout_and_limit(self):
        for _ in range(10): self.create()
        self.assertEqual(self.client.post("/beta/bounty/reports",headers=self.h,json=self.data).status_code,429)
        self.client.post("/auth/logout",headers=self.h)
        self.assertEqual(self.client.get("/beta/bounty/reports",headers=self.h).status_code,401)
    def test_persistent_encryption(self):
        with tempfile.TemporaryDirectory() as t:
            path=t+"/reports.db"; key=Fernet.generate_key()
            s=bounty.Store(path,key); r=s.create(self.a.address,bounty.Report(**{**self.data,"details":"Synthetic persistence test sentence."}));s.db.close()
            s=bounty.Store(path,key);row=s.db.execute("SELECT payload FROM reports WHERE id=?",(r["id"],)).fetchone();self.assertEqual(s.decode(row[0]),r);s.db.close()
    def test_private_fails_closed(self):
        with patch.dict(os.environ,{"SKAY_BOUNTY_MODE":"private","RAILWAY_VOLUME_MOUNT_PATH":""}):
            self.assertEqual(self.client.get("/beta/bounty/status").status_code,503)
