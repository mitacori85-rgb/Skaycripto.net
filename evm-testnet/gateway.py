"""Isolated disposable EVM test node; never connects to a live chain."""
import json
import os
import re
import signal
import subprocess
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, urlopen

CHAIN_ID = 784650
CHAIN_HEX = hex(CHAIN_ID)
UPSTREAM = "http://127.0.0.1:8545"
MAX_BODY = 65536
MAX_BATCH = 10
MAX_RESPONSE = 2 * 1024 * 1024
METHODS = frozenset("""
eth_chainId net_version web3_clientVersion eth_blockNumber eth_getBalance
eth_getTransactionCount eth_getCode eth_getStorageAt eth_getBlockByNumber
eth_getBlockByHash eth_getBlockTransactionCountByNumber eth_getTransactionByHash
eth_getTransactionReceipt eth_gasPrice eth_maxPriorityFeePerGas eth_feeHistory
eth_estimateGas eth_call eth_getLogs eth_sendRawTransaction eth_syncing
""".split())


def error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def upstream(request):
    data = json.dumps(request).encode()
    with urlopen(Request(UPSTREAM, data=data, headers={"Content-Type": "application/json"}), timeout=5) as response:
        body = response.read(MAX_RESPONSE + 1)
    if len(body) > MAX_RESPONSE:
        raise ValueError("response too large")
    return json.loads(body)


def node_call(method, params=None):
    result = upstream({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []})
    if "result" not in result:
        raise ValueError("node unavailable")
    return result["result"]


def dispatch(req, call=upstream):
    if not isinstance(req, dict):
        return error(None, -32600, "Invalid request")
    req_id = req.get("id")
    if req_id is not None and (isinstance(req_id, bool) or not isinstance(req_id, (str, int))):
        return error(None, -32600, "Invalid id")
    method = req.get("method")
    params = req.get("params", [])
    if req.get("jsonrpc") != "2.0" or not isinstance(method, str) or not isinstance(params, list):
        return error(req_id, -32600, "Invalid request")
    if method not in METHODS:
        return error(req_id, -32601, "Method not allowed on this testnet")
    # Do not forward user-supplied extension fields or notifications.
    try:
        result = call({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
        if not isinstance(result, dict) or result.get("id") != req_id:
            raise ValueError("invalid upstream response")
        return result
    except Exception:
        return error(req_id, -32000, "Test node unavailable")


def respond(payload, call=upstream):
    if isinstance(payload, list):
        if not payload or len(payload) > MAX_BATCH:
            return error(None, -32600, "Invalid batch size")
        return [dispatch(item, call) for item in payload]
    return dispatch(payload, call)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *_):
        pass

    def reply(self, status, payload=None):
        data = b"" if payload is None else json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "content-type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.reply(204)

    def do_GET(self):
        if self.path != "/health":
            return self.reply(404, {"error": "Use POST / or /rpc"})
        try:
            chain = node_call("eth_chainId")
            block = int(node_call("eth_blockNumber"), 16)
            if chain != CHAIN_HEX:
                raise ValueError("Wrong chain")
            return self.reply(200, {"status": "ok", "chain_id": CHAIN_ID, "block_number": block,
                                    "testnet": True, "persistent": False, "engine": "anvil"})
        except Exception:
            return self.reply(503, {"status": "unavailable"})

    def do_POST(self):
        if self.path not in ("/", "/rpc"):
            return self.reply(404, {"error": "Not found"})
        if self.headers.get("Transfer-Encoding"):
            return self.reply(400, error(None, -32600, "Unsupported encoding"))
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = -1
        if not 0 < size <= MAX_BODY:
            return self.reply(413, error(None, -32600, "Invalid body size"))
        try:
            payload = json.loads(self.rfile.read(size))
        except (ValueError, UnicodeError):
            return self.reply(400, error(None, -32700, "Parse error"))
        self.reply(200, respond(payload))


def main():
    # No fork, no unlocked accounts, no printed mnemonics, no persistent volume.
    child = subprocess.Popen(["anvil", "--host", "127.0.0.1", "--port", "8545",
                              "--chain-id", str(CHAIN_ID), "--accounts", "0", "--silent"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def terminate(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGINT, terminate)
    try:
        for _ in range(60):
            if child.poll() is not None:
                raise RuntimeError("Anvil exited")
            try:
                if node_call("eth_chainId") == CHAIN_HEX:
                    break
            except Exception:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("Anvil did not become ready")
        if node_call("eth_accounts") != []:
            raise RuntimeError("Unexpected unlocked accounts")
        # Optional funding of one public TEST-ONLY address; no key is requested or stored.
        address = os.getenv("TEST_FUNDED_ADDRESS", "")
        if address:
            if not re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
                raise ValueError("Invalid TEST_FUNDED_ADDRESS")
            node_call("anvil_setBalance", [address, hex(100 * 10**18)])
        print(f"Anvil startup verified: chain_id={CHAIN_ID}, block={node_call('eth_blockNumber')}, unlocked_accounts=0", flush=True)
        server = HTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler)
        server.timeout = 1
        while child.poll() is None:
            server.handle_request()
        raise RuntimeError("Anvil stopped")
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=5)


if __name__ == "__main__":
    main()
