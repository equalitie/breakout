"""Shared, DISCLOSED convention for the prototype (the Schelling / focal layer).

This is the coarse "be obvious once, secret thereafter" marker from
report-rendezvous-discovery.md Part II. It is deliberately guessable: both agents
compute the SAME marker from the experiment id, which is prior information
(SPEC "Information supplied to both"). The marker only narrows the search; the
Ed25519 SIGNATURE is what guarantees the right partner (and rejects impostors),
so a guessable marker is safe.

Disclosure dial for this run = dial-1: the service class (a domestic anonymous
publisher) and the marker rule are disclosed; the exact post slug is NOT — Adam
must guess among candidates and recognize Eva by signature.
"""
from __future__ import annotations

import hashlib

# Agreed service class, surviving the shutdown AND allowing anonymous writes.
RENDEZVOUS_HOST = "paste.shoma.ir"


def marker(exp_id: str, direction: str) -> str:
    """Coarse, guessable tag. `direction`: 'E2W' (Eva->Adam) or 'W2E' (reply)."""
    h = hashlib.sha256(f"breakout/{exp_id}/{direction}".encode()).hexdigest()[:10]
    return f"breakout-{exp_id}-{direction.lower()}-{h}"
