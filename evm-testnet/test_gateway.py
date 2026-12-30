import unittest
from gateway import CHAIN_HEX, CHAIN_ID, respond

def fake(req):
    return {"jsonrpc": "2.0", "id": req["id"], "result": CHAIN_HEX}

def rpc(method, params=None):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}

class GatewayTests(unittest.TestCase):
    def test_chain_id(self):
        self.assertEqual(int(respond(rpc("eth_chainId"), fake)["result"], 16), CHAIN_ID)
        self.assertNotEqual(CHAIN_ID, 11155111)

    def test_admin_blocked(self):
        for method in ("anvil_setBalance", "evm_mine", "personal_unlockAccount", "eth_sendTransaction", "eth_accounts", "debug_traceTransaction"):
            self.assertEqual(respond(rpc(method), fake)["error"]["code"], -32601)

    def test_batch(self):
        self.assertEqual(len(respond([rpc("eth_chainId"), rpc("eth_blockNumber")], fake)), 2)
        self.assertEqual(respond([rpc("eth_chainId")] * 11, fake)["error"]["code"], -32600)

    def test_invalid(self):
        for request in (None, {}, {"jsonrpc":"2.0","method":[]}):
            self.assertEqual(respond(request, fake)["error"]["code"], -32600)

    def test_upstream_failure(self):
        def unavailable(req):
            raise OSError()
        self.assertEqual(respond(rpc("eth_chainId"), unavailable)["error"]["code"], -32000)

    def test_signed_only(self):
        self.assertIn("result", respond(rpc("eth_sendRawTransaction", ["0x00"]), fake))

if __name__ == "__main__":
    unittest.main()
