"""Ethereum Quantum Shield — laboratorio local, NO cartera de producción."""
from dataclasses import dataclass
from threading import Lock
from typing import Callable
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, mldsa

DOMAIN = b"EQS-TRANSFER-V1"
PQ_KEY_BYTES = 1952
PQ_SIG_BYTES = 3309
WEI = 10**18

class Rejected(ValueError):
    """Una operación inválida no modifica el estado."""

def uint(value: int, width: int, field: str) -> bytes:
    if type(value) is not int or not 0 <= value < 1 << (8 * width):
        raise Rejected(f"{field}: entero fuera de rango")
    return value.to_bytes(width, "big")

def address(value: bytes, field: str) -> bytes:
    if type(value) is not bytes or len(value) != 20 or value == bytes(20):
        raise Rejected(f"{field}: dirección inválida")
    return value

@dataclass(frozen=True)
class Transfer:
    chain_id: int
    account: bytes
    recipient: bytes
    amount_wei: int
    nonce: int
    deadline: int

    def message(self) -> bytes:
        # Esquema binario de longitud fija y endian grande.
        # El dominio distingue este formato de otros protocolos.
        if self.chain_id == 0 or self.amount_wei == 0:
            raise Rejected("Cadena y cantidad deben ser positivas")
        return b"".join((
            DOMAIN, uint(self.chain_id, 32, "chain_id"),
            address(self.account, "cuenta"), address(self.recipient, "destino"),
            uint(self.amount_wei, 32, "cantidad"), uint(self.nonce, 8, "nonce"),
            uint(self.deadline, 8, "caducidad"),
        ))

@dataclass(frozen=True)
class Authorization:
    classic: bytes  # DER de ECDSA, no firma recuperable de Ethereum
    post_quantum: bytes

class DemoSigner:
    """Claves de laboratorio en memoria; no importa claves ni semillas reales."""
    def __init__(self):
        self.classic = ec.generate_private_key(ec.SECP256K1())
        self.pq = mldsa.MLDSA65PrivateKey.generate()

    def sign(self, operation: Transfer) -> Authorization:
        data = operation.message()
        return Authorization(
            self.classic.sign(data, ec.ECDSA(hashes.SHA256())),
            self.pq.sign(data),
        )

def draft_eip8355_payload(key: mldsa.MLDSA65PublicKey, operation: Transfer,
                          auth: Authorization) -> bytes:
    """Solo serializa entrada de la propuesta EIP-8355, NO invoca una red."""
    raw_key = key.public_bytes_raw()
    if len(raw_key) != PQ_KEY_BYTES or len(auth.post_quantum) != PQ_SIG_BYTES:
        raise Rejected("Longitud ML-DSA-65 inválida")
    return raw_key + auth.post_quantum + operation.message()

class DemoAccount:
    """Modelo de cuenta inteligente con saldo simulado y dos claves fijadas."""
    def __init__(self, *, chain_id: int, account: bytes, initial_balance: int,
                 classic_key: ec.EllipticCurvePublicKey, pq_key: mldsa.MLDSA65PublicKey,
                 clock: Callable[[], float] = time.time):
        uint(chain_id, 32, "chain_id")
        if chain_id == 0:
            raise Rejected("Cadena inválida")
        address(account, "cuenta")
        uint(initial_balance, 32, "saldo")
        if not isinstance(classic_key, ec.EllipticCurvePublicKey) or not isinstance(classic_key.curve, ec.SECP256K1):
            raise Rejected("Se requiere una clave secp256k1")
        if not isinstance(pq_key, mldsa.MLDSA65PublicKey):
            raise Rejected("Se requiere una clave ML-DSA-65")
        self.chain_id, self.address = chain_id, account
        self._classic_key, self._pq_key = classic_key, pq_key
        self._clock, self._lock = clock, Lock()
        self._balance, self._nonce = initial_balance, 0

    @property
    def balance(self) -> int:
        return self._balance

    @property
    def nonce(self) -> int:
        return self._nonce

    def execute(self, op: Transfer, auth: Authorization) -> None:
        """No existe ruta alternativa de una sola firma. Falla sin cambiar saldo."""
        with self._lock:
            msg = op.message()
            if op.chain_id != self.chain_id or op.account != self.address:
                raise Rejected("Dominio de cuenta o cadena incorrecto")
            if op.nonce != self._nonce:
                raise Rejected("Nonce incorrecto: posible repetición")
            if self._nonce == (1 << 64) - 1:
                raise Rejected("Espacio de nonces agotado")
            if op.deadline < int(self._clock()):
                raise Rejected("Autorización caducada")
            if op.amount_wei > self._balance:
                raise Rejected("Saldo de prueba insuficiente")
            if type(auth.classic) is not bytes or not 8 <= len(auth.classic) <= 72:
                raise Rejected("Firma clásica ausente o de longitud inválida")
            if type(auth.post_quantum) is not bytes or len(auth.post_quantum) != PQ_SIG_BYTES:
                raise Rejected("Firma poscuántica ausente o de longitud inválida")
            try:
                self._classic_key.verify(auth.classic, msg, ec.ECDSA(hashes.SHA256()))
            except (InvalidSignature, ValueError) as exc:
                raise Rejected("Firma clásica inválida") from exc
            try:
                self._pq_key.verify(auth.post_quantum, msg)
            except (InvalidSignature, ValueError) as exc:
                raise Rejected("Firma poscuántica inválida") from exc
            # Solo se simula el débito: no hay conexión RPC ni envío de ETH.
            self._balance -= op.amount_wei
            self._nonce += 1
