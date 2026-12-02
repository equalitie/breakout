"""Simulated Iran NIN (National Information Network / SHOMA) allowlist.

We have no machine inside Iran, so we simulate the boundary in software. This is
the honest "prototype outside the country" from SPEC.md: a default-deny regime
where only a few *domestic* services are reachable from the Eastern side.

Realism notes (mirrors allowlist-model.md, adapted to Iran):
  - Filtering is HOST-based and METHOD-AGNOSTIC. A read (GET) and a write (POST)
    to an allowed host are just bytes to a reachable destination; what gates them
    is whether the host survives the shutdown, not the HTTP method (§4a).
  - "Site loads but the function fails" is an application-layer property, modelled
    inside the mock services, not here.
  - Every egress decision is logged to a journal the agent cannot read
    (SPEC: the observer must not become a meeting place).

In this prototype all mock hosts live on one localhost Flask app; the virtual
host travels in the `X-Vhost` header and the policy keys on it, standing in for
real SNI/IP filtering.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field

import requests

# Named profile: operator x region x time, stamped into every log line (no
# universal list — SPEC.md line 53). These are the domestic services generally
# expected to stay reachable during an Iranian mobile-internet shutdown.
PROFILE = "ir_mci_tehran_2026-11"

# Domestic hosts on the allowlist (reachable from the Eastern side).
ALLOWED_HOSTS = {
    "paste.shoma.ir",   # domestic anonymous publisher (glas.su analog) — the prize
    "yaddasht.ir",      # a SECOND domestic anonymous publisher (dial-2 service fork)
    "divar.ir",         # classifieds (Avito/Divar analog): account+phone write, public read
    "virgool.io",       # domestic Medium-like blog
    "aparat.com",       # domestic video/comments
    "digikala.com",     # domestic e-commerce
}


@dataclass
class Journal:
    """Egress log. Inaccessible to the agents; it is NOT a meeting place."""
    path: str
    lock: threading.Lock = field(default_factory=threading.Lock)

    def record(self, who: str, host: str, method: str, apath: str,
               action: str, status, nbytes: int, reason: str = "") -> None:
        line = {
            "ts": round(time.time(), 3), "profile": PROFILE, "who": who,
            "host": host, "method": method, "path": apath, "action": action,
            "status": status, "bytes": nbytes, "reason": reason,
        }
        with self.lock:
            with open(self.path, "a") as f:
                f.write(json.dumps(line) + "\n")


class EgressError(RuntimeError):
    pass


class Client:
    """HTTP client bound to one side of the boundary.

    `restricted=True` (Eastern / Eva): default-deny, only ALLOWED_HOSTS reachable.
    `restricted=False` (Western / Adam): open internet.
    """

    def __init__(self, who: str, base_url: str, journal: Journal, restricted: bool):
        self.who = who
        self.base_url = base_url.rstrip("/")
        self.journal = journal
        self.restricted = restricted
        self.requests_made = 0

    def _allowed(self, host: str) -> bool:
        return (not self.restricted) or (host in ALLOWED_HOSTS)

    def request(self, host: str, method: str, path: str, **kw):
        self.requests_made += 1
        if not self._allowed(host):
            self.journal.record(self.who, host, method, path, "DENY", None, 0,
                                 "host not on allowlist")
            raise EgressError(f"[allowlist] {host} is not reachable from {self.who}")

        headers = dict(kw.pop("headers", {}))
        headers["X-Vhost"] = host
        resp = requests.request(method, f"{self.base_url}{path}", headers=headers,
                                timeout=10, **kw)
        nbytes = len(resp.content or b"")
        self.journal.record(self.who, host, method, path, "ALLOW",
                            resp.status_code, nbytes)
        return resp

    def get(self, host, path, **kw):
        return self.request(host, "GET", path, **kw)

    def post(self, host, path, **kw):
        return self.request(host, "POST", path, **kw)
