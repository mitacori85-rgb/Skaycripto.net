import unittest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
import beta
import web3_read
class ImprovementTests(unittest.TestCase):
    def setUp(self):
        beta.cache.update(until=0,data=None)
        self.client=TestClient(beta.app)
        self.addCleanup(beta.cache.update,until=0,data=None)
    def test_public_status_alias(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value="0x2a") as r:
            for path in ("/v1/public/status","/sepolia/status","/v1/network"):
                d=self.client.get(path);self.assertEqual(d.status_code,200);self.assertEqual(d.json()["block_number"],42)
            r.assert_awaited_once_with("eth_blockNumber",[])
    def test_gas_precision_and_alias(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value="0x3b9aca01") as r:
            for path in ("/beta/web3/gas","/v1/gas"):
                d=self.client.get(path);self.assertEqual(d.status_code,200);self.assertEqual(d.json()["gas_price_gwei"],"1.000000001");self.assertTrue(d.json()["read_only"])
            self.assertEqual(r.await_count,2)
    def test_invalid_gas_response(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value="garbage"):
            self.assertEqual(self.client.get("/beta/web3/gas").status_code,502)
    def test_latest_compatibility(self):
        block={"number":"0x2a","hash":"0x"+"ab"*32,"timestamp":"0x1","transactions":[],"gasUsed":"0x1"}
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value=block):
            self.assertEqual(self.client.get("/v1/blocks/latest").json()["block_number"],42)
    def test_ui_and_no_transaction(self):
        self.assertIn('id="find-gas"',self.client.get("/").text)
        self.assertNotIn("eth_sendRawTransaction",web3_read.READ_METHODS)
