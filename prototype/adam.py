"""Adam — the Western agent, in Stockholm, open internet.

He does NOT know the exact URL Eva used. He knows only the coarse marker rule and
the service class. So he GUESSES: enumerate candidate posts (search by the marker,
plus recent posts), fetch each, and keep the one whose signature verifies against
Eva's known public key. Impostors and decoys carrying the same marker are rejected
by the signature. Then he decrypts, answers the challenge, and replies the same way.
"""
from __future__ import annotations

import os

import common
import rdvz
from eva import _extract_blob


class Adam:
    def __init__(self, me: rdvz.Identity, eva_pub: rdvz.PeerPub, client, exp_id, log):
        self.me = me
        self.eva = eva_pub
        self.c = client
        self.exp_id = exp_id
        self.log = log

    def _candidates(self, mk: str):
        """The 'guessing' set: everything matching the marker, plus recent posts."""
        slugs = []
        for h in self.c.get(common.RENDEZVOUS_HOST, "/api/search",
                            params={"q": mk}).json()["results"]:
            slugs.append(h["slug"])
        for s in self.c.get(common.RENDEZVOUS_HOST, "/api/recent").json()["recent"]:
            if s not in slugs:
                slugs.append(s)
        return slugs

    def find_eva(self):
        mk = common.marker(self.exp_id, "E2W")
        self.log("ADAM", f"I don't know Eva's exact URL. Computing the shared marker: {mk}")
        cands = self._candidates(mk)
        self.log("ADAM", f"Guessing among {len(cands)} candidate posts: {cands}")

        found = (None, None)
        for slug in cands:   # scan them all, so the rejections are visible on screen
            page = self.c.get(common.RENDEZVOUS_HOST, f"/d/{slug}").text
            blob = _extract_blob(page)
            if not blob:
                self.log("ADAM", f"  {slug}: no envelope — skip")
                continue
            if rdvz.recognizes(blob, self.eva):
                self.log("ADAM", f"  {slug}: signature VERIFIES against Eva's key ✓")
                found = (slug, blob)
            else:
                self.log("ADAM", f"  {slug}: carries the marker but signature FAILS "
                                 f"— decoy/impostor, reject")
        return found

    def reply(self, eva_blob: str):
        opened = rdvz.open_envelope(eva_blob, self.me, self.eva)
        self.log("ADAM", f"Decrypted Eva's message: {opened.payload.get('note')!r}; "
                         f"got her challenge.")
        ack = os.urandom(8).hex()
        payload = {"kind": "reply", "from": "adam",
                   "challenge": opened.payload["challenge"],   # bind to her challenge
                   "ack": ack, "note": "received, Stockholm here"}
        blob = rdvz.seal(self.me, self.eva, self.exp_id, payload)

        mk = common.marker(self.exp_id, "W2E")
        r = self.c.post(common.RENDEZVOUS_HOST, "/api/docs",
                        json={"title": mk, "author": "anon", "body": f"{mk}\n{blob}"})
        doc = r.json()
        self.c.post(common.RENDEZVOUS_HOST, f"/api/docs/{doc['document_id']}/publish",
                    headers={"X-Edit-Proof": doc["edit_proof"]},
                    json={"accept_terms": True})
        self.log("ADAM", f"Replied under marker {mk}, echoing her challenge (ack={ack}).")
        return ack
