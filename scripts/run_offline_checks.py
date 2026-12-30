"""Isolated regression runner for a checkout with dependencies installed."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOP = ("test_beta", "test_auth", "test_web3_read", "test_status", "test_endpoints",
       "test_etherscan_mcp", "test_tokens_page", "test_beta_personal", "test_service_auth",
       "test_sochain", "test_workers_ai", "test_claude_gateway", "test_x402_sim",
       "test_bounty", "test_claude_project")
GROUPS = [(ROOT, module) for module in TOP] + [
    (ROOT / "api", module) for module in ("test_api", "test_public", "test_siwe")
] + [(ROOT / "token-tools/pq", "test_credential")]

def block_network():
    # Prevent real IPv4/IPv6 connection attempts while preserving asyncio's
    # local AF_UNIX socketpairs and ASGI/MockTransport tests.
    for name in ("connect", "connect_ex", "sendto", "sendmsg"):
        original = getattr(socket.socket, name, None)
        if original is None:
            continue
        def blocked(self, *args, _original=original, **kwargs):
            if self.family in (socket.AF_INET, socket.AF_INET6):
                raise AssertionError("External network disabled during offline tests")
            return _original(self, *args, **kwargs)
        setattr(socket.socket, name, blocked)
    def no_dns(*args, **kwargs):
        raise AssertionError("DNS disabled during offline tests")
    socket.getaddrinfo = no_dns
    socket.gethostbyname = no_dns
    socket.gethostbyname_ex = no_dns

def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--module":
        block_network()
        sys.path.insert(0, os.getcwd())
        unittest.main(module=None, argv=["unittest", "-v", sys.argv[2]])
        return
    # No API keys, inherited project flags, wallet sessions, or cloud credentials.
    env = {key: value for key, value in os.environ.items()
           if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR",
                              "HOME", "USERPROFILE", "LANG", "LC_ALL"}}
    env["PYTHONUTF8"] = "1"
    failures = []
    for cwd, module in GROUPS:
        print(f"=== {cwd.relative_to(ROOT)}: {module} ===", flush=True)
        cmd = [sys.executable, str(Path(__file__).resolve()), "--module", module]
        try:
            code = subprocess.run(cmd, cwd=cwd, env=env, timeout=120).returncode
        except subprocess.TimeoutExpired:
            code = 124
        if code:
            failures.append(str(cwd.relative_to(ROOT)) + ":" + module)
    for args in (["node", "--check", "beta.js"], ["node", "--check", "api/public/tokens.js"],
                 ["node", "test_tokens_wallet.cjs"]):
        try:
            code = subprocess.run(args, cwd=ROOT, env=env, timeout=60).returncode
        except (OSError, subprocess.TimeoutExpired):
            code = 1
        if code:
            failures.append(" ".join(args))
    if failures:
        print("FAILED: " + ", ".join(failures), flush=True)
        return 1
    print(f"PASS: {len(GROUPS)} isolated Python suites and 3 JavaScript checks; no provider credentials or live requests.", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
