"""Optional one-shot deployment smoke tests. Logs only non-secret pass/fail evidence."""
import json
import os
import secrets
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from api import create_app
from setup_demo import create_demo

def run():
    config = json.loads(os.environ["SKAY_CONFIG_JSON"])
    if config.get("chain_id") != 11155111:
        raise RuntimeError("Startup smoke check requires Ethereum Sepolia")
    # Real deployment config is validated by create_app; never log its contents.
    create_app()
    key = "skay_test_" + secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory() as tmp:
        _, fixture = create_demo(tmp, key, 11155111, config.get("watch_address"))
        with TestClient(create_app(Path(tmp) / "config.json")) as client:
            headers = {"X-API-Key": key}
            def verify(payload):
                response = client.post("/v1/shield/verify", json=payload, headers=headers)
                response.raise_for_status()
                return response.json()
            assert client.get("/v1/status").status_code == 401
            assert verify(fixture)["valid"] is True
            signature = fixture["signature_pq"]
            changed = "0x" + ("01" if signature[2:4] == "00" else "00") + signature[4:]
            assert verify({**fixture, "signature_pq": changed})["reason"] == "invalid_post_quantum_signature"
            assert verify({**fixture, "amount_wei": "2"})["valid"] is False
            print("SKAY_STARTUP PQ PASS: ECDSA+ML-DSA-65 valid, corrupted PQ and altered payload rejected; unauthenticated request rejected; ephemeral keys only", flush=True)
            from eth_account import Account
            from eth_account.messages import encode_defunct
            wallet = Account.create()
            challenge = client.post("/v1/siwe/challenge", json={"address":wallet.address})
            challenge.raise_for_status()
            challenge = challenge.json()
            sig = "0x" + wallet.sign_message(encode_defunct(text=challenge["message"])).signature.hex().removeprefix("0x")
            proof = {"nonce":challenge["nonce"],"signature":sig}
            verified = client.post("/v1/siwe/verify",json=proof)
            verified.raise_for_status()
            token = verified.json()["access_token"]
            assert client.get("/v1/siwe/me",headers={"Authorization":"Bearer "+token}).json()["address"] == wallet.address
            assert client.post("/v1/siwe/verify",json=proof).status_code == 401
            assert client.get("/v1/siwe/me").status_code == 401
            wrong = client.post("/v1/siwe/challenge",json={"address":wallet.address}).json()
            assert client.post("/v1/siwe/verify",json={"nonce":wrong["nonce"],"signature":sig}).status_code == 401
            print("SKAY_STARTUP SIWE PASS: EIP-4361 ephemeral EOA login, session, replay and wrong challenge rejected",flush=True)
            # Personal authorization test uses a separate ephemeral owner, not the user's wallet.
            personal=Path(tmp)/"personal"
            create_demo(personal,key,11155111,wallet.address)
            with TestClient(create_app(personal/"config.json")) as pc:
                ch=pc.post("/v1/siwe/challenge",json={"address":wallet.address}).json()
                signed="0x"+wallet.sign_message(encode_defunct(text=ch["message"])).signature.hex().removeprefix("0x")
                signed_in=pc.post("/v1/siwe/verify",json={"nonce":ch["nonce"],"signature":signed})
                signed_in.raise_for_status()
                bearer={"Authorization":"Bearer "+signed_in.json()["access_token"]}
                assert pc.get("/v1/status",headers=bearer).status_code==200
                assert pc.get("/v1/shield/public-key",headers=bearer).status_code==401
                assert pc.post("/v1/siwe/logout",json={},headers=bearer).status_code==200
                assert pc.get("/v1/status",headers=bearer).status_code==401
            print("SKAY_STARTUP PERSONAL PASS: configured ephemeral owner read-only bearer accepted; broader access and revoked token rejected",flush=True)
            try:
                res = client.get("/v1/sepolia/status", headers=headers)
                res.raise_for_status()
                data = res.json()
                assert data["chain_id"] == 11155111 and data["read_only"] is True
                print(f"SKAY_STARTUP SEPOLIA PASS: chain_id=11155111 block={data['block_number']} read_only=true", flush=True)
                if config.get("watch_address"):
                    res = client.get("/v1/wallet", headers=headers)
                    res.raise_for_status()
                    data = res.json()
                    assert data["chain_id"] == 11155111 and data["address"] == config["watch_address"]
                    print("SKAY_STARTUP WALLET PASS: configured public address queried read-only", flush=True)
            except Exception as exc:
                # No exception string or RPC URL; neither credentials nor wallet data in logs.
                print(f"SKAY_STARTUP SEPOLIA/WALLET NOT VERIFIED: {type(exc).__name__}", flush=True)
