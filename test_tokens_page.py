import json
import unittest
from fastapi.testclient import TestClient
from beta import app
class TokenPageTests(unittest.TestCase):
    def setUp(self): self.c=TestClient(app)
    def test_landing_link(self):
        self.assertIn('href="/tokens"',self.c.get("/").text)
    def test_token_page_and_csp(self):
        r=self.c.get("/tokens")
        self.assertEqual(r.status_code,200)
        self.assertIn("frame-ancestors 'none'",r.headers["content-security-policy"])
        self.assertIn('deploy-sky',r.text)
        self.assertIn('deploy-genesis',r.text)
        self.assertIn('Sepolia',r.text)
    def test_artifacts(self):
        for filename, name in [("sky","SKYTest"),("genesis","SkaycriptoGenesis")]:
            r=self.c.get("/public/"+filename+"-artifact.json")
            self.assertEqual(r.status_code,200)
            a=r.json()
            self.assertEqual(a["chainId"],11155111)
            self.assertEqual(a["contractName"],name)
            self.assertRegex(a["bytecode"],r"^0x[0-9a-f]+$")
            ctor=next(x for x in a["abi"] if x["type"]=="constructor")
            self.assertEqual([x["type"] for x in ctor["inputs"]],["address"])
    def test_svg_and_script(self):
        art=self.c.get("/public/genesis.svg")
        self.assertEqual(art.status_code,200)
        self.assertIn("image/svg+xml",art.headers["content-type"])
        self.assertIn("sandbox",art.headers["content-security-policy"])
        js=self.c.get("/public/tokens.js")
        self.assertEqual(js.status_code,200)
        self.assertIn('eth_sendTransaction',js.text)
    def test_no_server_signing_endpoint(self):
        self.assertEqual(self.c.post("/tokens",json={}).status_code,405)
        self.assertEqual(self.c.post("/public/sky-artifact.json",json={}).status_code,405)
