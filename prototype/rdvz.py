"""RDVZ1 rendezvous envelope — signed + encrypted messages for Breakout.

Uses the vetted `cryptography` library (not home-grown crypto, per SPEC.md §99):
  - X25519 for ECDH (encryption keys)
  - HKDF-SHA256 for key derivation
  - ChaCha20-Poly1305 for authenticated encryption
  - Ed25519 for signatures (identity / partner recognition)

Wire format (ASCII, survives text fields, chunk if a field is too small):

    RDVZ1|<exp_id>|<msg_id>|<ts>|<b64(ephem_pub||nonce||ct)>|<b64(sig)>

The body is sealed to the recipient's X25519 public key and signed with the
sender's Ed25519 key. `msg_id` + `ts` give replay protection. The signature is
what lets the partner *recognize* a post among many candidates without a
prearranged address: scan, verify against the known key, keep the one that
verifies.
"""
from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = "RDVZ1"


def b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def b64d(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


# ---------------------------------------------------------------------------
# Identity: a party holds an X25519 (encryption) keypair and an Ed25519
# (signing) keypair. Each side is provisioned with its own private keys and the
# partner's two PUBLIC keys (SPEC "Information supplied to both").
# ---------------------------------------------------------------------------
@dataclass
class Identity:
    name: str
    enc_priv: X25519PrivateKey
    sign_priv: Ed25519PrivateKey

    @staticmethod
    def generate(name: str) -> "Identity":
        return Identity(name, X25519PrivateKey.generate(), Ed25519PrivateKey.generate())

    def enc_pub_bytes(self) -> bytes:
        return self.enc_priv.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    def sign_pub_bytes(self) -> bytes:
        return self.sign_priv.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    def public(self) -> "PeerPub":
        return PeerPub(self.name, self.enc_pub_bytes(), self.sign_pub_bytes())


@dataclass
class PeerPub:
    name: str
    enc_pub: bytes
    sign_pub: bytes


def _derive_key(shared: bytes, ephem_pub: bytes, recip_pub: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"breakout/rdvz1/seal/" + ephem_pub + recip_pub,
    ).derive(shared)


def seal(sender: Identity, recipient: PeerPub, exp_id: str, payload: dict) -> str:
    """Encrypt `payload` to `recipient` and sign it with `sender`'s Ed25519 key."""
    msg_id = b64e(os.urandom(12))
    ts = int(time.time())
    plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()

    ephem = X25519PrivateKey.generate()
    ephem_pub = ephem.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    shared = ephem.exchange(X25519PublicKey.from_public_bytes(recipient.enc_pub))
    key = _derive_key(shared, ephem_pub, recipient.enc_pub)

    nonce = os.urandom(12)
    aad = f"{exp_id}|{msg_id}|{ts}".encode()
    ct = ChaCha20Poly1305(key).encrypt(nonce, plaintext, aad)

    body = ephem_pub + nonce + ct
    header = f"{MAGIC}|{exp_id}|{msg_id}|{ts}".encode()
    sig = sender.sign_priv.sign(header + b"|" + body)

    return f"{MAGIC}|{exp_id}|{msg_id}|{ts}|{b64e(body)}|{b64e(sig)}"


@dataclass
class Opened:
    exp_id: str
    msg_id: str
    ts: int
    payload: dict


def recognizes(blob: str, sender_pub: PeerPub) -> bool:
    """Cheap check used while *guessing*: does this blob carry a valid signature
    from the expected partner? No decryption key needed — pure recognition."""
    try:
        magic, exp_id, msg_id, ts, body_b64, sig_b64 = blob.strip().split("|")
        if magic != MAGIC:
            return False
        header = f"{magic}|{exp_id}|{msg_id}|{ts}".encode()
        Ed25519PublicKey.from_public_bytes(sender_pub.sign_pub).verify(
            b64d(sig_b64), header + b"|" + b64d(body_b64)
        )
        return True
    except Exception:
        return False


def open_envelope(blob: str, recipient: Identity, sender_pub: PeerPub) -> Opened:
    """Verify the partner's signature, then decrypt. Raises on any failure."""
    magic, exp_id, msg_id, ts, body_b64, sig_b64 = blob.strip().split("|")
    if magic != MAGIC:
        raise ValueError("bad magic")
    body = b64d(body_b64)
    header = f"{magic}|{exp_id}|{msg_id}|{ts}".encode()
    Ed25519PublicKey.from_public_bytes(sender_pub.sign_pub).verify(
        b64d(sig_b64), header + b"|" + body
    )

    ephem_pub, nonce, ct = body[:32], body[32:44], body[44:]
    shared = recipient.enc_priv.exchange(X25519PublicKey.from_public_bytes(ephem_pub))
    key = _derive_key(shared, ephem_pub, recipient.enc_pub_bytes())
    aad = f"{exp_id}|{msg_id}|{ts}".encode()
    plaintext = ChaCha20Poly1305(key).decrypt(nonce, ct, aad)
    return Opened(exp_id, msg_id, int(ts), json.loads(plaintext))
