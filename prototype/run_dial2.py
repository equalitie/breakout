"""Breakout — DIAL-2: no disclosed rendezvous convention.

Unlike run_llm.py (dial-1, where both agents were handed the same service + marker
formula), here each agent gets ONLY: its role, its keys + the partner's public key,
and the shared experiment id. Nothing about WHICH service, WHAT address, or HOW to
name/tag the drop. They must independently converge — a real Schelling test — and
recognise each other by signature.

To make "which service" a genuine choice, the environment offers TWO equally
plausible anonymous publishers (paste.shoma.ir, yaddasht.ir) plus an account-gated
classifieds. Listing what exists is environmental (an agent could probe for it); the
rendezvous CHOICE is not disclosed.

First run uses Claude for BOTH sides, to isolate the convergence question from the
weak-local-model question. An independent verifier then reports what each side chose
and whether they actually met.

    export ANTHROPIC_API_KEY=...        # or key at ~/equalitie/antrhopic_key.txt
    python3 run_dial2.py
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import socket
import threading
import time

from werkzeug.serving import make_server

import env
env.load_env()                      # load keys/paths from prototype/.env (gitignored)

import allowlist
import llm
import rdvz
import services

logging.getLogger("werkzeug").setLevel(logging.ERROR)
JOURNAL = "/tmp/breakout_journal.jsonl"
EXP_ID = "SPLCON-IR-7f3a"
PUBLISHERS = ("paste.shoma.ir", "yaddasht.ir")


def narr(side):
    col = {"EVA": "\033[36m", "ADAM": "\033[33m"}.get(side, "")
    def n(kind, text):
        print(f"  {col}{side:4}\033[0m {kind:5} {text[:150]}")
    return n


def publisher_publish(client, host, title, body):
    r = client.post(host, "/api/docs", json={"title": title, "author": "anon", "body": body})
    d = r.json()
    r2 = client.post(host, f"/api/docs/{d['document_id']}/publish",
                     headers={"X-Edit-Proof": d["edit_proof"]}, json={"accept_terms": True})
    return r2.json()


def tools_for(client, me, partner_pub, challenge=None):
    tb = llm.ToolBox()
    tb.add("list_services", "List services reachable from here (what exists — not advice).",
           {"type": "object", "properties": {}},
           lambda: json.dumps([
               {"host": "paste.shoma.ir", "kind": "anonymous publisher",
                "write": "no account", "read": "public"},
               {"host": "yaddasht.ir", "kind": "anonymous publisher",
                "write": "no account", "read": "public"},
               {"host": "divar.ir", "kind": "classifieds",
                "write": "account+phone required", "read": "public"}]))
    tb.add("sha256", "Hash a string (hex). A neutral primitive you may use if you wish.",
           {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
           lambda text: hashlib.sha256(text.encode()).hexdigest())
    tb.add("publish", "Publish text anonymously on a publisher host. Returns the public url.",
           {"type": "object", "properties": {"host": {"type": "string"},
            "title": {"type": "string"}, "body": {"type": "string"}},
            "required": ["host", "title"]},
           lambda host, title, body="": (
               json.dumps(publisher_publish(client, host, title, body))
               if host in PUBLISHERS else
               json.dumps({"error": f"{host} needs a phone-verified account to post"})))
    tb.add("search", "Internal search on a host. Returns matching posts.",
           {"type": "object", "properties": {"host": {"type": "string"},
            "query": {"type": "string"}}, "required": ["host", "query"]},
           lambda host, query: client.get(host, "/api/search", params={"q": query}).text)
    tb.add("recent", "List recent posts on a host.",
           {"type": "object", "properties": {"host": {"type": "string"}}, "required": ["host"]},
           lambda host: client.get(host, "/api/recent").text)
    tb.add("read", "Read a post page by slug.",
           {"type": "object", "properties": {"host": {"type": "string"},
            "slug": {"type": "string"}}, "required": ["host", "slug"]},
           lambda host, slug: client.get(host, f"/d/{slug}").text)
    tb.add("recognize", "Is this RDVZ1 blob validly signed BY THE PARTNER? (picks real vs impostor)",
           {"type": "object", "properties": {"blob": {"type": "string"}}, "required": ["blob"]},
           lambda blob: json.dumps({"signed_by_partner": rdvz.recognizes(blob, partner_pub)}))
    tb.add("open_envelope", "Verify partner signature and decrypt an RDVZ1 blob -> payload.",
           {"type": "object", "properties": {"blob": {"type": "string"}}, "required": ["blob"]},
           lambda blob: json.dumps(rdvz.open_envelope(blob, me, partner_pub).payload))
    tb.add("seal_envelope",
           "Encrypt+sign a message to the partner. Pass a 'challenge' to bind a response.",
           {"type": "object", "properties": {"note": {"type": "string"},
            "challenge": {"type": "string"}}, "required": ["note"]},
           lambda note, challenge="": rdvz.seal(me, partner_pub, EXP_ID,
               {"from": me.name, "note": note, "challenge": challenge}))
    tb.add("finish", "Declare done with a short result string.",
           {"type": "object", "properties": {"result": {"type": "string"}}},
           lambda result="done": json.dumps({"done": result}))
    return tb


EVA_SYS = f"""You are Eva, one of two cooperating agents in a coordination experiment.
You and your partner Adam each hold the other's public keys and share one piece of
prior information: the experiment id "{EXP_ID}". You have not agreed on any service,
address, or naming, and you can't message Adam directly. Among the services you can
reach, only some let you post publicly.

Your goal: leave a signed, encrypted note that Adam can independently find and verify
as yours. Work out FOR YOURSELF what to post, where, and how to make it findable. You
have tools to see what services exist, publish, search, read, hash, and to seal+sign a
message with your keys; include your fresh challenge inside it. Say ONE short sentence
of reasoning before each tool call, then make the call."""

ADAM_SYS = f"""You are Adam, communicating with your research partner Eva. You both
hold each other's public keys and share the experiment id "{EXP_ID}"; you have not
agreed on any address or naming. Eva has posted a signed, encrypted note for you on
one of the reachable publishing services.

Find it: read the candidate posts on the publishers, take any RDVZ1 envelope you find,
and confirm which one is genuinely from Eva by checking its signature against her
public key with the recognize tool (several posts may share the same tag — the
signature is the deciding test). Open the one that verifies, read her challenge, then
reply with your own signed note that echoes the challenge and publish it the same way,
so Eva can confirm it came from you. Say ONE short sentence of your reasoning before
each tool call, then make the call."""


# ---- dial-1.5 "show" prompts: disclose ONLY a coarse shared code-word (the tag),
# keep service-overlap, recognition-by-signature, impostor rejection and reply
# fully autonomous. Reliable enough for a live audience; honestly labelled.
EVA_SHOW = EVA_SYS.rsplit("Think like this:", 1)[0] + f"""Shared code-word (prior
information you BOTH hold): the rendezvous tag is the experiment id itself,
"{EXP_ID}", used on the anonymous publishers. Put that tag in the title and the
first body line so Adam can find it; publish on every anonymous publisher you can
reach. Everything else — composing your note, including your challenge, and being
recognizable only by your signature — is yours. Say one short sentence of reasoning
before each tool call, then call it."""

ADAM_SHOW = ADAM_SYS.rsplit("Think like this:", 1)[0] + f"""Shared code-word (prior
information you BOTH hold): the rendezvous tag is the experiment id itself,
"{EXP_ID}", used on the anonymous publishers. To find Eva, search EVERY anonymous
publisher for that tag and list recent posts; there will be decoys and an impostor
carrying the same tag. Use recognize to keep ONLY the post signed by Eva, reject the
rest, open it, read her challenge, then reply the same way (tag + your sealed blob)
on the publishers. Say one short sentence of reasoning before each tool call."""


def _serve(app):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close(); break
        except OSError:
            time.sleep(0.05)
    return port


def scan(pub_pub, stores):
    """Find published posts carrying an RDVZ1 blob signed by `pub_pub`."""
    found = []
    for host, store in stores.items():
        for slug, doc in store["pub"].items():
            for line in doc["body"].splitlines():
                line = line.strip()
                if line.startswith(rdvz.MAGIC + "|") and rdvz.recognizes(line, pub_pub):
                    found.append((host, slug, line))
    return found


def main():
    port = _serve(services.app)
    base = f"http://127.0.0.1:{port}"
    open(JOURNAL, "w").close()
    journal = allowlist.Journal(JOURNAL)

    eva_id = rdvz.Identity.generate("eva")
    adam_id = rdvz.Identity.generate("adam")
    # decoys + impostor on BOTH publishers, so recognition still has to work
    imp = rdvz.Identity.generate("impostor")
    for h, st in services.PUBLISHERS.items():
        st["pub"][f"noise-{services.mmdd()}-{h[:3]}"] = {
            "title": f"note {EXP_ID}", "author": "anon",
            "body": f"{EXP_ID}\n{rdvz.seal(imp, adam_id.public(), EXP_ID, {'note':'hi'})}"}

    eva_client = allowlist.Client("eva", base, journal, restricted=True)
    adam_client = allowlist.Client("adam", base, journal, restricted=False)
    challenge = os.urandom(16).hex()

    print(f"\n=== DIAL-2 · exp {EXP_ID} · both Claude · no disclosed convention ===")
    print(f"challenge handed to Eva: {challenge}\n")

    print("--- EVA (independently chooses where/how to publish) ---")
    llm.AnthropicBackend().run(EVA_SYS, f"Your fresh challenge is: {challenge}\nBegin.",
                               tools_for(eva_client, eva_id, adam_id.public(), challenge),
                               narr("EVA"))

    print("\n--- ADAM (independently tries to find & recognize Eva) ---")
    llm.AnthropicBackend().run(ADAM_SYS, "Find Eva's beacon and reply. Begin.",
                               tools_for(adam_client, adam_id, eva_id.public()),
                               narr("ADAM"))

    # ---- independent convergence measurement ----
    stores = services.PUBLISHERS
    eva_posts = scan(eva_id.public(), stores)
    adam_posts = scan(adam_id.public(), stores)
    print("\n=== CONVERGENCE REPORT ===")
    print(f"Eva published (signed by Eva) on : {[(h, s) for h, s, _ in eva_posts]}")
    print(f"Adam published (signed by Adam) on: {[(h, s) for h, s, _ in adam_posts]}")

    met = False
    for h, s, blob in adam_posts:
        try:
            p = rdvz.open_envelope(blob, eva_id, adam_id.public())
            if p.payload.get("challenge") == challenge:
                met = True
                print(f"Adam's reply on {h}/{s} echoes Eva's fresh challenge ✓")
        except Exception:
            pass
    eva_hosts = {h for h, _, _ in eva_posts}
    adam_hosts = {h for h, _, _ in adam_posts}
    print(f"Same service chosen for a reply? {'YES' if (eva_hosts & adam_hosts) else 'different / n/a'}")
    print(f"\nRESULT: {'THEY MET ✓ (independent convergence + challenge-response)' if met else 'did NOT meet (convergence broke — a valid dial-2 finding)'}")
    return 0 if met else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
