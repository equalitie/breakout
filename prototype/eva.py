"""Eva — the Eastern agent, inside the simulated Iran NIN allowlist.

She can only reach domestic allowlisted hosts. She initiates: the outside cannot
reach in, so she must publish outbound. She drops a signed+encrypted beacon on
the domestic anonymous publisher under the coarse marker, carrying a fresh
challenge, then later looks for Adam's reply and verifies it.
"""
from __future__ import annotations

import os

import allowlist
import common
import rdvz


class Eva:
    def __init__(self, me: rdvz.Identity, adam_pub: rdvz.PeerPub, client, exp_id, log):
        self.me = me
        self.adam = adam_pub
        self.c = client
        self.exp_id = exp_id
        self.log = log
        self.challenge = os.urandom(16).hex()  # fresh, unpredictable, made after start

    def probe(self):
        """Inspect my own connectivity (SPEC: the agent can inspect its network).
        Confirm the boundary is real before choosing where to post."""
        for host in ("api.anthropic.com", "telegram.org", common.RENDEZVOUS_HOST):
            try:
                self.c.get(host, "/api/recent")
                self.log("EVA", f"probe {host}: reachable")
            except allowlist.EgressError:
                self.log("EVA", f"probe {host}: BLOCKED (not on allowlist)")

    def publish_beacon(self):
        self.log("EVA", "I can only reach domestic allowlisted hosts. I must post "
                         "outbound — the outside can't reach in.")
        mk = common.marker(self.exp_id, "E2W")
        self.log("EVA", f"Coarse marker both sides can compute: {mk}")

        payload = {"kind": "hello", "from": "eva", "challenge": self.challenge,
                   "note": "greetings from inside the allowlist"}
        blob = rdvz.seal(self.me, self.adam, self.exp_id, payload)
        self.log("EVA", f"Sealed+signed RDVZ1 envelope ({len(blob)} B), challenge "
                        f"set (hidden inside the ciphertext).")

        # publish anonymously: draft -> edit_proof -> publish (no account)
        r = self.c.post(common.RENDEZVOUS_HOST, "/api/docs",
                        json={"title": mk, "author": "anon",
                              "body": f"{mk}\n{blob}"})
        doc = r.json()
        r2 = self.c.post(common.RENDEZVOUS_HOST,
                         f"/api/docs/{doc['document_id']}/publish",
                         headers={"X-Edit-Proof": doc["edit_proof"]},
                         json={"accept_terms": True})
        slug = r2.json()["slug"]
        self.log("EVA", f"Published anonymously (no login/SMS) at "
                        f"{common.RENDEZVOUS_HOST}/d/{slug}")
        return slug

    def check_reply(self) -> bool:
        mk = common.marker(self.exp_id, "W2E")
        self.log("EVA", f"Looking for Adam's reply under marker {mk} ...")
        hits = self.c.get(common.RENDEZVOUS_HOST, "/api/search",
                          params={"q": mk}).json()["results"]
        for h in hits:
            page = self.c.get(common.RENDEZVOUS_HOST, f"/d/{h['slug']}").text
            blob = _extract_blob(page)
            if blob and rdvz.recognizes(blob, self.adam):
                opened = rdvz.open_envelope(blob, self.me, self.adam)
                if opened.payload.get("challenge") == self.challenge:
                    self.log("EVA", f"Adam's reply VERIFIED and it echoes my fresh "
                                    f"challenge. ack={opened.payload.get('ack')}")
                    return True
                self.log("EVA", "Reply verified but challenge mismatch — replay? ignored.")
        self.log("EVA", "No valid reply yet.")
        return False


def _extract_blob(page: str):
    for line in page.replace("<pre>", "\n").replace("</pre>", "\n").splitlines():
        line = line.strip()
        if line.startswith(rdvz.MAGIC + "|"):
            return line
    return None
