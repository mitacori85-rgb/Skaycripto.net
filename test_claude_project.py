"""Offline MCP protocol/manifest regression coverage."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent

class ClaudeProjectTests(unittest.TestCase):
    def test_config(self):
        server = json.loads((ROOT / ".mcp.json").read_text())["mcpServers"]
        self.assertEqual(set(server), {"skaycripto-audit"})
        self.assertEqual(server["skaycripto-audit"], {"type": "stdio", "command": "python", "args": ["scripts/skay_mcp.py"]})
        config = json.loads((ROOT / ".claude/settings.json").read_text())
        self.assertFalse(config["enableAllProjectMcpServers"])
        self.assertEqual(config["permissions"]["defaultMode"], "plan")

    def test_stdio(self):
        def req(i, method, params=None):
            return {"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}}
        calls = [
            req(1, "initialize", {"protocolVersion": "2025-11-25"}),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            req(2, "tools/list"),
            req(3, "tools/call", {"name": "inspect_components", "arguments": {}}),
            req(4, "tools/call", {"name": "execute_shell"}),
            req(5, "tools/call", {"name": "inspect_components", "arguments": {"path": ".env"}}),
            req(6, "resources/read", {"uri": "file:///private.pem"}),
        ]
        output = subprocess.run([sys.executable, str(ROOT / "scripts/skay_mcp.py")],
            input="\n".join(map(json.dumps, calls)) + "\n", capture_output=True,
            text=True, check=True, timeout=10, cwd=ROOT)
        self.assertEqual(output.stderr, "")
        data = [json.loads(line) for line in output.stdout.splitlines()]
        self.assertEqual([line["id"] for line in data], [1, 2, 3, 4, 5, 6])
        self.assertEqual(data[0]["result"]["protocolVersion"], "2025-11-25")
        tools = data[1]["result"]["tools"]
        self.assertEqual(len(tools), 1)
        self.assertTrue(tools[0]["annotations"]["readOnlyHint"])
        audit = json.loads(data[2]["result"]["content"][0]["text"])
        self.assertEqual(audit["configured_chain_id"], 11155111)
        self.assertFalse(audit["live_connectivity_verified"])
        self.assertFalse(audit["network_calls"])
        self.assertEqual(audit["network_profile"]["name"], "SkayScan")
        self.assertFalse(audit["network_profile"]["independent_chain"])
        self.assertTrue(audit["network_profile"]["read_only"])
        self.assertFalse(audit["network_profile"]["broadcast_enabled"])
        self.assertTrue(audit["components"]["skayscan"]["files_present"])
        self.assertTrue(all(c["files_present"] for c in audit["components"].values()))
        for item in data[3:]:
            self.assertIn("error", item)

if __name__ == "__main__":
    unittest.main()
