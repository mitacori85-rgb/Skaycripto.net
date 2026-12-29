"""Offline ML-DSA-65 proof of possession for staging research only.
Do not upload the encrypted private key or passphrase; no blockchain signing.
"""
from __future__ import annotations
import argparse,base64,getpass,hashlib,json,os,re,secrets,time
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import mldsa

AUDIENCE="skaycripto.net/personal-credential-test"
DOMAIN=b"SKAYCRIPTO-PERSONAL-PQ-TEST-V1\x00"

def write_new(path,data,mode=0o600):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,mode),"wb") as f:
        f.write(data)
def load_json(path):
    p=Path(path)
    if p.stat().st_size>20000: raise ValueError("Archivo demasiado grande")
    return json.loads(p.read_bytes())
def canonical(o):
    return json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()
def b64(b): return base64.b64encode(b).decode()
def unb64(s,size):
    if not isinstance(s,str):raise ValueError("Base64 inválido")
    b=base64.b64decode(s,validate=True)
    if len(b)!=size:raise ValueError("Longitud inválida")
    return b
def fingerprint(raw):return hashlib.sha256(raw).hexdigest()
def generate(directory,password):
    if len(password)<12:raise ValueError("Usa una contraseña de al menos 12 caracteres")
    directory=Path(directory);directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    private=directory/"private.pem";public=directory/"public.json"
    if private.exists() or public.exists():raise FileExistsError("Credencial existente; usa otra carpeta")
    key=mldsa.MLDSA65PrivateKey.generate()
    raw=key.public_key().public_bytes_raw()
    encrypted=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(password))
    write_new(private,encrypted)
    write_new(public,canonical({"algorithm":"ML-DSA-65","key":b64(raw),"fingerprint_sha256":fingerprint(raw)}),0o644)
    return fingerprint(raw)
def challenge(path,now=None):
    now=int(time.time()) if now is None else now
    data={"audience":AUDIENCE,"nonce":secrets.token_hex(32),"issued_at":now,"expires_at":now+300}
    write_new(path,canonical(data))
    return data
def validate(ch,now=None):
    now=int(time.time()) if now is None else now
    if not isinstance(ch,dict) or set(ch)!={"audience","nonce","issued_at","expires_at"} or ch["audience"]!=AUDIENCE or not isinstance(ch["nonce"],str) or not re.fullmatch("[a-f0-9]{64}",ch["nonce"]):
        raise ValueError("Desafío inválido")
    if type(ch["issued_at"]) is not int or type(ch["expires_at"]) is not int or ch["expires_at"]-ch["issued_at"]!=300 or not ch["issued_at"]<=now<ch["expires_at"]:
        raise ValueError("Desafío vencido o inválido")
def message(ch,fp):return DOMAIN+canonical({"challenge":ch,"fingerprint_sha256":fp})
def sign(private_path,password,challenge_path,proof_path,now=None):
    ch=load_json(challenge_path);validate(ch,now)
    key=serialization.load_pem_private_key(Path(private_path).read_bytes(),password)
    if not isinstance(key,mldsa.MLDSA65PrivateKey):raise ValueError("Tipo de clave inválido")
    raw=key.public_key().public_bytes_raw();fp=fingerprint(raw)
    write_new(proof_path,canonical({"fingerprint_sha256":fp,"signature":b64(key.sign(message(ch,fp)))}))
def verify(public_path,challenge_path,proof_path,now=None):
    public=load_json(public_path);ch=load_json(challenge_path);proof=load_json(proof_path);validate(ch,now)
    if set(public)!={"algorithm","key","fingerprint_sha256"} or public["algorithm"]!="ML-DSA-65":raise ValueError("Credencial pública inválida")
    raw=unb64(public["key"],1952);fp=fingerprint(raw)
    if set(proof)!={"fingerprint_sha256","signature"} or public["fingerprint_sha256"]!=fp or proof["fingerprint_sha256"]!=fp:raise ValueError("Huella inválida")
    mldsa.MLDSA65PublicKey.from_public_bytes(raw).verify(unb64(proof["signature"],3309),message(ch,fp))
    # A trusted verifier must hold the expected challenge and public key.
    # Mark this challenge consumed atomically; never trust a challenge supplied by the signer.
    write_new(str(challenge_path)+".used",b"verified\n")
    return True
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    x=sub.add_parser("generate");x.add_argument("directory")
    x=sub.add_parser("challenge");x.add_argument("challenge")
    x=sub.add_parser("sign");x.add_argument("private");x.add_argument("challenge");x.add_argument("proof")
    x=sub.add_parser("verify");x.add_argument("public");x.add_argument("challenge");x.add_argument("proof")
    a=p.parse_args()
    if a.command=="generate":
        password=getpass.getpass("Contraseña de clave privada (12+ caracteres): ")
        if password!=getpass.getpass("Repite contraseña: "):p.error("No coinciden")
        print("Huella pública SHA-256:",generate(a.directory,password.encode()))
    elif a.command=="challenge":challenge(a.challenge);print("Desafío creado; válido 5 minutos.")
    elif a.command=="sign":sign(a.private,getpass.getpass("Contraseña: ").encode(),a.challenge,a.proof);print("Prueba firmada.")
    elif a.command=="verify":verify(a.public,a.challenge,a.proof);print("Firma válida; desafío consumido.")
if __name__=="__main__":
    try:main()
    except Exception as exc:
        raise SystemExit("No se completó: "+type(exc).__name__) from None
