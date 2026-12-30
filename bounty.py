"""Skay Bounty: private, test-only reports. No blockchain writes or payments."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from app import authenticated, request_origin, CHAIN_ID

router = APIRouter(prefix="/beta/bounty", tags=["Skay Bounty"])
COMPONENTS = Literal["fastapi", "siwe", "sepolia", "quantum-shield", "contracts", "sochain", "cloudflare"]
SEVERITIES = Literal["informational", "low", "medium", "high", "critical"]
STATUSES = Literal["received", "triaged", "resolved", "duplicate"]
DEMO_TITLE = "Reporte sintético de prueba"
DEMO_DETAILS = "Ejemplo ficticio; no describe una vulnerabilidad real."
lock = threading.RLock()
_store = None

class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    component: COMPONENTS
    severity: SEVERITIES
    title: str = Field(min_length=8, max_length=100)
    details: str = Field(min_length=20, max_length=1500)

class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: STATUSES

class Store:
    def __init__(self, path=None, key=None):
        self.demo = path is None
        self.key = key or Fernet.generate_key()
        self.cipher = Fernet(self.key)
        self.db = sqlite3.connect(path or ":memory:", check_same_thread=False)
        if path:
            os.chmod(path, 0o600)
        self.db.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, owner TEXT NOT NULL, payload BLOB NOT NULL)")
        self.db.execute("CREATE INDEX IF NOT EXISTS report_owner ON reports(owner)")
        self.db.commit()

    def owner(self, address):
        return hmac.new(self.key, address.lower().encode(), hashlib.sha256).hexdigest()

    def encode(self, value):
        return self.cipher.encrypt(json.dumps(value, ensure_ascii=False).encode())

    def decode(self, value):
        try:
            return json.loads(self.cipher.decrypt(value))
        except (InvalidToken, ValueError):
            raise HTTPException(503, "Almacenamiento no disponible") from None

    def create(self, address, data):
        owner = self.owner(address)
        if self.demo and (data.title != DEMO_TITLE or data.details != DEMO_DETAILS):
            raise HTTPException(403, "Solo reportes sintéticos mientras no exista almacenamiento persistente")
        with self.db:
            if self.db.execute("SELECT count(*) FROM reports").fetchone()[0] >= 1000:
                raise HTTPException(429, "Capacidad de pruebas agotada")
            if self.db.execute("SELECT count(*) FROM reports WHERE owner=?", (owner,)).fetchone()[0] >= 10:
                raise HTTPException(429, "Límite de reportes por cuenta")
            value = dict(id=secrets.token_hex(16), **data.model_dump(), status="received",
                         created_at=int(time.time()), demo=self.demo, reward="none")
            self.db.execute("INSERT INTO reports VALUES (?, ?, ?)", (value["id"], owner, self.encode(value)))
        return value

def store():
    global _store
    with lock:
        if _store is None:
            mode = os.getenv("SKAY_BOUNTY_MODE", "demo")
            try:
                if mode == "demo":
                    _store = Store()
                elif mode == "private":
                    mount = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "")
                    key = os.environ["SKAY_BOUNTY_ENCRYPTION_KEY"].encode()
                    root = Path(mount)
                    if not mount or not root.is_absolute() or not root.is_mount():
                        raise ValueError("Persistent mount required")
                    _store = Store(str(root / "bounty.sqlite3"), key)
                else:
                    raise ValueError("Invalid mode")
            except (OSError, ValueError, KeyError, sqlite3.Error):
                raise HTTPException(503, "Almacenamiento no disponible") from None
        return _store

def identity(request):
    request_origin(request)
    values = request.headers.getlist("authorization")
    if len(values) != 1:
        raise HTTPException(401, "Sesion requerida")
    _, address = authenticated(values[0])
    return address

def reviewer(address):
    return address.lower() in {v.strip().lower() for v in os.getenv("SKAY_BOUNTY_REVIEWERS", "").split(",") if v.strip()}

@router.get("/status")
def status():
    s = store()
    return {"program":"Skay Bounty", "mode":"demo" if s.demo else "private",
            "persistent":not s.demo, "chain_id":CHAIN_ID, "authentication":"SIWE",
            "reports_private":True, "quantum_shield":"experimental-off-chain",
            "real_funds":False, "broadcast":False, "rewards":"none"}

@router.post("/reports", status_code=201)
def create(data: Report, request: Request):
    address = identity(request)
    s = store()
    with lock:
        return s.create(address, data)

@router.get("/reports")
def listing(request: Request):
    address = identity(request)
    s = store()
    with lock:
        if reviewer(address):
            rows = s.db.execute("SELECT payload FROM reports ORDER BY rowid DESC LIMIT 100").fetchall()
        else:
            rows = s.db.execute("SELECT payload FROM reports WHERE owner=? ORDER BY rowid DESC LIMIT 100", (s.owner(address),)).fetchall()
        return {"reports":[s.decode(row[0]) for row in rows], "reviewer":reviewer(address)}

@router.get("/reports/{report_id}")
def get(report_id: str, request: Request):
    address = identity(request)
    s = store()
    with lock:
        row = s.db.execute("SELECT owner,payload FROM reports WHERE id=?", (report_id,)).fetchone()
        if not row or (not reviewer(address) and not hmac.compare_digest(row[0], s.owner(address))):
            raise HTTPException(404, "Reporte no encontrado")
        return s.decode(row[1])

@router.post("/reports/{report_id}/review")
def review(report_id: str, data: Review, request: Request):
    address = identity(request)
    if not reviewer(address):
        raise HTTPException(403, "Revisor requerido")
    s = store()
    with lock, s.db:
        row = s.db.execute("SELECT payload FROM reports WHERE id=?", (report_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Reporte no encontrado")
        value = s.decode(row[0])
        allowed = {"received":{"triaged","duplicate"}, "triaged":{"resolved","duplicate"}, "resolved":set(), "duplicate":set()}
        if data.status not in allowed[value["status"]]:
            raise HTTPException(409, "Transición inválida")
        value["status"] = data.status
        s.db.execute("UPDATE reports SET payload=? WHERE id=?", (s.encode(value), report_id))
        return value
