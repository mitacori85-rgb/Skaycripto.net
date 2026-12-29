"""Generate a fresh offline key and public verifier configuration. TEST ONLY."""
import argparse
import os
import getpass
import hashlib
import json
import secrets
import time
import re
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from shield import DemoSigner, Transfer, WEI

def create_demo(directory, api_key, chain=31337, watch_address=None):
    if chain not in (1337,31337,11155111):
        raise ValueError("Solo redes de prueba")
    if not api_key.startswith("skay_test_") or len(api_key)<40:
        raise ValueError("Clave de pruebas inválida")
    if watch_address is not None and (not re.fullmatch(r"0x[0-9a-fA-F]{40}",watch_address) or int(watch_address,16)==0):
        raise ValueError("Dirección pública inválida")
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    config_path=directory/"config.json"
    fixture_path=directory/"demo_request.json"
    if config_path.exists() or fixture_path.exists():
        raise FileExistsError("Ya existe una configuración. Usa otro directorio o rota el entorno de prueba.")
    signer=DemoSigner()
    # Dirección de identificador de dominio ficticia; NO es la dirección EOA del firmante.
    account=secrets.token_bytes(20)
    op=Transfer(chain,account,secrets.token_bytes(20),WEI,0,int(time.time())+3600)
    signed=signer.sign(op)
    config={
        "api_key_sha256":hashlib.sha256(api_key.encode()).hexdigest(),
        "chain_id":chain,
        "account":"0x"+account.hex(),
        "classic_public_key":"0x"+signer.classic.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.CompressedPoint).hex(),
        "pq_public_key":"0x"+signer.pq.public_key().public_bytes_raw().hex(),
    }
    if watch_address:config["watch_address"]=watch_address
    fixture={
        "chain_id":op.chain_id,"account":"0x"+op.account.hex(),
        "recipient":"0x"+op.recipient.hex(),"amount_wei":str(op.amount_wei),
        "nonce":op.nonce,"deadline":op.deadline,
        "signature_classic":"0x"+signed.classic.hex(),
        "signature_pq":"0x"+signed.post_quantum.hex(),
    }
    # Store only public keys and SHA-256 of the API key; private signing keys stay ephemeral.
    with os.fdopen(os.open(config_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w") as f: json.dump(config,f,indent=2)
    with os.fdopen(os.open(fixture_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w") as f: json.dump(fixture,f,indent=2)
    return config,fixture

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--directory",default="config")
    p.add_argument("--chain-id",default=31337,type=int)
    p.add_argument("--reuse-test-key",action="store_true",help="Enter previous demo key via hidden prompt")
    p.add_argument("--watch-address",help="Dirección pública de consulta, sin clave privada")
    a=p.parse_args()
    key=getpass.getpass("Clave de prueba previamente generada: ") if a.reuse_test_key else "skay_test_"+secrets.token_urlsafe(32)
    create_demo(a.directory,key,a.chain_id,a.watch_address)
    print("Configuración pública y solicitud de prueba creadas.")
    if not a.reuse_test_key:
        print("Guarda esta nueva clave de prueba en tu gestor local. No es una clave de producción:")
        print(key)
    print("La clave privada criptográfica no se conserva; no se puede firmar otra operación con esta cuenta ficticia.")
    print("La solicitud de prueba caduca en una hora.")
if __name__=="__main__": main()
