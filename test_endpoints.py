"""Consolidated Sepolia endpoints: mocked upstream, no funding or key imports."""
import unittest
from unittest.mock import AsyncMock, patch
from datetime import datetime, timezone

from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient

import app as auth
import beta
import web3_read

ADDRESS = "0x" + "11" * 20
HASH = "0x" + "ab" * 32
BLOCK = {"number":"0x2a", "hash":HASH, "timestamp":"0x100",
         "transactions":[HASH], "gasUsed":"0x5208"}
RECEIPT = {"transactionHash":HASH, "blockNumber":"0x2a", "from":ADDRESS,
           "to":None, "status":"0x1", "gasUsed":"0x5208"}

class EndpointTests(unittest.TestCase):
    def setUp(self):
        # Reset process-local test gates and fixture state only; production remains bounded.
        beta.app.middleware_stack = None
        beta.cache.update(until=0, data=None)
        with auth.lock:
            auth.challenges.clear()
            auth.sessions.clear()
        self.client = TestClient(beta.app)

    def test_gas_aliases_and_exact_units(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value="0x3b9aca01") as read:
            a=self.client.get("/v1/gas")
            b=self.client.get("/beta/web3/gas")
            self.assertEqual(a.status_code,200)
            self.assertEqual(a.json(),b.json())
            self.assertEqual(a.json()["gas_price_wei"],"1000000001")
            self.assertEqual(a.json()["gas_price_gwei"],"1.000000001")
            self.assertTrue(a.json()["estimate_only"])
            self.assertTrue(a.json()["read_only"])
            self.assertEqual(read.await_count,2)
            read.assert_awaited_with("eth_gasPrice",[])

    def test_gas_malformed_response(self):
        for val in (None, "0x00", True, "bad", "0x"+"a"*65):
            with patch.object(web3_read,"read",new_callable=AsyncMock,return_value=val):
                self.assertEqual(self.client.get("/v1/gas").status_code,502)

    def test_public_balance_aliases(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value="0x1") as read:
            a=self.client.get("/v1/wallet/"+ADDRESS)
            b=self.client.get("/beta/web3/addresses/"+ADDRESS)
            self.assertEqual(a.status_code,200)
            self.assertEqual(a.json(),b.json())
            self.assertEqual(a.json()["balance_test_eth"],"0.000000000000000001")
            self.assertEqual(a.json()["balance_wei"],"1")
            self.assertFalse(a.json()["ownership_verified"])
            self.assertTrue(a.json()["read_only"])
            read.assert_awaited_with("eth_getBalance",[ADDRESS,"latest"])
        self.assertEqual(self.client.get("/beta/web3/wallet").status_code,401)

    def test_public_balance_exact_uint256(self):
        value=2**256-1
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value=hex(value)):
            result=self.client.get("/v1/wallet/"+ADDRESS).json()
            self.assertEqual(result["balance_wei"],str(value))
            whole,frac=divmod(value,10**18)
            self.assertEqual(result["balance_test_eth"],f"{whole}.{frac:018d}")

    def test_bad_public_address_never_calls_rpc(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock) as read:
            self.assertEqual(self.client.get("/v1/wallet/not-an-address").status_code,422)
            self.assertEqual(self.client.get("/beta/web3/addresses/not-an-address").status_code,422)
            read.assert_not_awaited()

    def test_network_alias_shares_cache(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value="0x2a") as read:
            a=self.client.get("/v1/network")
            b=self.client.get("/sepolia/status")
            self.assertEqual(a.status_code,200)
            self.assertEqual(a.json(),b.json())
            self.assertTrue(a.json()["read_only"])
            read.assert_awaited_once_with("eth_blockNumber",[])

    def test_latest_alias_uses_original_block_data(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value=BLOCK) as read:
            a=self.client.get("/v1/blocks/latest")
            self.assertEqual(a.status_code,200)
            self.assertEqual(a.json()["timestamp"],datetime.fromtimestamp(256,timezone.utc).isoformat())
            self.assertEqual(a.json()["timestamp_unix"],256)
            self.assertEqual(a.json()["block_number"],42)
            self.assertEqual(a.json()["transaction_hashes"],[HASH])
            read.assert_awaited_once_with("eth_getBlockByNumber",["latest",False])

    def test_timestamp_out_of_range_is_error(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value={**BLOCK,"timestamp":hex(2**256-1)}):
            self.assertEqual(self.client.get("/v1/blocks/latest").status_code,502)

    def test_receipt_alias_preserves_checks(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value=RECEIPT):
            r=self.client.get("/v1/transactions/"+HASH)
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.json()["evm_success"])
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value=None):
            self.assertEqual(self.client.get("/v1/transactions/"+HASH).status_code,404)
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value={**RECEIPT,"status":"0x2"}):
            self.assertEqual(self.client.get("/v1/transactions/"+HASH).status_code,502)

    def test_shared_limit_and_no_store(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value="0x1") as read:
            for i in range(30):
                path="/v1/gas" if i%2 else "/beta/web3/gas"
                self.assertEqual(self.client.get(path).status_code,200)
            r=self.client.get("/v1/gas")
            self.assertEqual(r.status_code,429)
            self.assertEqual(r.headers["cache-control"],"no-store")
            self.assertGreater(int(r.headers["retry-after"]),0)
            self.assertEqual(read.await_count,30)

    def test_no_transaction_broadcast(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock) as read:
            self.assertEqual(self.client.post("/v1/transactions",json={}).status_code,404)
            self.assertEqual(self.client.post("/beta/web3/gas",json={}).status_code,405)
            self.assertNotIn("eth_sendRawTransaction",web3_read.READ_METHODS)
            self.assertNotIn("eth_sendTransaction",web3_read.READ_METHODS)
            read.assert_not_awaited()

    def test_extra_auth_fields_rejected_and_not_echoed(self):
        w=Account.create()
        r=self.client.post("/auth/nonce",json={"address":w.address,"private_key":"synthetic-not-a-key"})
        self.assertEqual(r.status_code,422)
        self.assertNotIn("synthetic-not-a-key",r.text)
        c=self.client.post("/auth/nonce",json={"address":w.address}).json()
        s="0x"+w.sign_message(encode_defunct(text=c["message"])).signature.hex().removeprefix("0x")
        r=self.client.post("/auth/verify",json={"nonce":c["nonce"],"message":c["message"],"signature":s,"seed":"synthetic-not-a-seed"})
        self.assertEqual(r.status_code,422)
        self.assertNotIn("synthetic-not-a-seed",r.text)

    def test_failed_signatures_expire_only_the_challenge(self):
        w=Account.create()
        c=self.client.post("/auth/nonce",json={"address":w.address}).json()
        other=Account.create()
        wrong="0x"+other.sign_message(encode_defunct(text=c["message"])).signature.hex().removeprefix("0x")
        payload={"nonce":c["nonce"],"message":c["message"],"signature":wrong}
        for _ in range(auth.MAX_SIGNATURE_ATTEMPTS):
            self.assertEqual(self.client.post("/auth/verify",json=payload).status_code,401)
        valid="0x"+w.sign_message(encode_defunct(text=c["message"])).signature.hex().removeprefix("0x")
        self.assertEqual(self.client.post("/auth/verify",json={**payload,"signature":valid}).status_code,401)
        fresh=self.client.post("/auth/nonce",json={"address":w.address}).json()
        valid="0x"+w.sign_message(encode_defunct(text=fresh["message"])).signature.hex().removeprefix("0x")
        self.assertEqual(self.client.post("/auth/verify",json={"nonce":fresh["nonce"],"message":fresh["message"],"signature":valid}).status_code,200)

    def test_security_headers(self):
        r=self.client.get("/health")
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertEqual(r.headers["x-frame-options"],"DENY")
        self.assertEqual(r.headers["referrer-policy"],"no-referrer")
        self.assertEqual(r.headers["x-content-type-options"],"nosniff")

    def test_legacy_public_status_uses_shared_cache(self):
        with patch.object(web3_read,"read",new_callable=AsyncMock,return_value="0x2a") as read:
            base=self.client.get("/v1/network")
            legacy=self.client.get("/v1/public/status")
            self.assertEqual(legacy.status_code,200)
            for key in ("chain_id","block_number","checked_at","connected","read_only"):
                self.assertEqual(legacy.json()[key],base.json()[key])
            self.assertEqual(legacy.json()["version"],"0.6.10-beta")
            self.assertNotIn("rpc_url",legacy.json())
            read.assert_awaited_once_with("eth_blockNumber",[])
