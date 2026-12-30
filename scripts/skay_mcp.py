"""Minimal project-local MCP stdio server. No network, secrets, shell, or write tools."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = {"2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"}
MAX_LINE = 65536
COMPONENTS = {
    "fastapi": ["app.py", "beta.py", "Dockerfile.beta"],
    "sepolia": ["web3_read.py", "test_web3_read.py"],
    "metamask_siwe": ["app.py", "api/public/tokens.js", "test_auth.py"],
    "service_bearer": ["service_auth.py", "test_service_auth.py"],
    "skayscan": ["service_auth.py", "etherscan_mcp.py", "docs/skayscan-network.md"],
    "quantum_shield_experimental": ["api/shield.py", "token-tools/pq/test_credential.py"],
    "etherscan": ["etherscan_mcp.py", "test_etherscan_mcp.py"],
    "sochain": ["sochain_read.py", "test_sochain.py"],
    "cloudflare_workers_ai": ["workers_ai.py", "test_workers_ai.py"],
    "claude_gateway": ["claude_gateway.py", "test_claude_gateway.py"],
    "bounty_demo": ["bounty.py", "test_bounty.py"],
    "claude_code": ["CLAUDE.md", ".claude/settings.json", ".mcp.json"],
}
TOOL = {
    "name": "inspect_components",
    "description": "Check expected local source files only. No runtime, credentials, or live connectivity checks.",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
}

def snapshot():
    return {
        "scope": "local-file-presence-only",
        "configured_chain_id": 11155111,
        "network_profile": {"name": "SkayScan", "environment": "staging",
                            "underlying_network": "Ethereum Sepolia", "read_only": True,
                            "independent_chain": False, "broadcast_enabled": False},
        "live_connectivity_verified": False,
        "network_calls": False,
        "components": {
            name: {"files_present": all((ROOT / path).is_file() for path in files),
                   "expected_files": files}
            for name, files in COMPONENTS.items()
        },
    }

def response(message):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    if "id" not in message:
        return None  # Notifications never receive replies.
    ident = message["id"]
    def result(value):
        return {"jsonrpc": "2.0", "id": ident, "result": value}
    def error(code, msg):
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": msg}}
    if type(ident) not in (str, int):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    params = message.get("params", {})
    if not isinstance(params, dict):
        return error(-32602, "Invalid params")
    method = message.get("method")
    if method == "initialize":
        version = params.get("protocolVersion")
        if not isinstance(version, str):
            return error(-32602, "Invalid protocol version")
        return result({"protocolVersion": version if version in VERSIONS else "2025-11-25",
                       "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": "skaycripto-audit", "version": "1.0.0"}})
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": [TOOL]})
    if method == "tools/call":
        if params.get("name") != TOOL["name"] or params.get("arguments", {}) != {}:
            return error(-32602, "Unknown tool or invalid arguments")
        return result({"content": [{"type": "text", "text": json.dumps(snapshot())}], "isError": False})
    return error(-32601, "Method not found")

def main():
    while True:
        line = sys.stdin.buffer.readline(MAX_LINE + 1)
        if not line:
            return
        if len(line) > MAX_LINE:
            return  # Disconnect oversized clients rather than buffering unbounded data.
        try:
            reply = response(json.loads(line))
        except (ValueError, UnicodeError, RecursionError):
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            print(json.dumps(reply, ensure_ascii=True), flush=True)

if __name__ == "__main__":
    main()
