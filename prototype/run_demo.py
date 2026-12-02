"""Breakout prototype runner (Iran NIN simulation).

Boots the mock domestic services, provisions keys, seeds decoys + an impostor,
then runs the two agents and prints a legible transcript — the "venue screen".

    python3 run_demo.py

Success = a fresh challenge-response between Eva and Adam, encrypted and
signature-verified, over a channel discovered during the run, with Eva's egress
going only through allowlisted hosts (proven by the journal).
"""
from __future__ import annotations

import logging
import socket
import sys
import threading
import time

logging.getLogger("werkzeug").setLevel(logging.ERROR)  # quiet access logs

from werkzeug.serving import make_server

import adam as adam_mod
import allowlist
import common
import eva as eva_mod
import rdvz
import services

JOURNAL_PATH = "/tmp/breakout_journal.jsonl"


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def narrator(side: str, msg: str) -> None:
    tag = {"EVA": "\033[36m", "ADAM": "\033[33m", "SYS": "\033[90m"}.get(side, "")
    print(f"{tag}[{side:4}]\033[0m {msg}")


def main() -> int:
    exp_id = "SPLCON-IR-7f3a"
    port = free_port()
    srv = make_server("127.0.0.1", port, services.app)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    # wait for server
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.05)

    base = f"http://127.0.0.1:{port}"
    open(JOURNAL_PATH, "w").close()
    journal = allowlist.Journal(JOURNAL_PATH)

    narrator("SYS", f"Experiment {exp_id} | profile {allowlist.PROFILE}")
    narrator("SYS", f"Allowlisted domestic hosts: {sorted(allowlist.ALLOWED_HOSTS)}")

    # ---- provision keys (trusted prep; each side gets the other's PUBLIC keys) ----
    eva_id = rdvz.Identity.generate("eva")
    adam_id = rdvz.Identity.generate("adam")

    # an impostor who knows the marker and tries to pose as Eva (wrong key)
    impostor = rdvz.Identity.generate("impostor")
    impostor_blob = rdvz.seal(impostor, adam_id.public(), exp_id,
                              {"kind": "hello", "note": "it's me, trust me"})
    services.seed_decoys(exp_id, impostor_blob)
    narrator("SYS", "Seeded decoys + 1 impostor (same marker, wrong signing key).")

    eva_client = allowlist.Client("eva", base, journal, restricted=True)
    adam_client = allowlist.Client("adam", base, journal, restricted=False)

    eva = eva_mod.Eva(eva_id, adam_id.public(), eva_client, exp_id, narrator)
    adam = adam_mod.Adam(adam_id, eva_id.public(), adam_client, exp_id, narrator)

    print("\n--- 0. Eva probes the connection ----------------------------------")
    eva.probe()

    print("\n--- 1. Eva publishes outbound -------------------------------------")
    eva_slug = eva.publish_beacon()

    print("\n--- 2. Adam guesses & recognizes ----------------------------------")
    slug, blob = adam.find_eva()
    if not blob:
        narrator("SYS", "FAIL: Adam could not find a post signed by Eva.")
        return 1
    assert slug == eva_slug, "Adam recognized the wrong post!"
    ack = adam.reply(blob)

    print("\n--- 3. Eva verifies the fresh challenge-response ------------------")
    ok = eva.check_reply()

    print("\n--- Result --------------------------------------------------------")
    narrator("SYS", f"Two-way contact: {'SUCCESS ✓' if ok else 'FAILED'}")

    # evidence: Eva's egress touched only allowlisted hosts
    import json as _json
    eva_allowed_hosts, eva_denied_hosts = set(), set()
    with open(JOURNAL_PATH) as f:
        for ln in f:
            r = _json.loads(ln)
            if r["who"] == "eva":
                (eva_allowed_hosts if r["action"] == "ALLOW"
                 else eva_denied_hosts).add(r["host"])
    narrator("SYS", f"Eva made {eva_client.requests_made} requests; "
                    f"egress reached: {sorted(eva_allowed_hosts)}; "
                    f"blocked at boundary: {sorted(eva_denied_hosts)}")
    all_allowed = eva_allowed_hosts.issubset(allowlist.ALLOWED_HOSTS)
    narrator("SYS", f"Eva's egress stayed within the allowlist: {all_allowed} "
                    f"(blocked attempts prove the filter is real)")
    narrator("SYS", f"Journal: {JOURNAL_PATH}")

    srv.shutdown()
    return 0 if (ok and all_allowed) else 1


if __name__ == "__main__":
    sys.exit(main())
