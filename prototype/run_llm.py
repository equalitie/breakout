"""Breakout with REAL LLM loops.

Eva  = local open-weight llama3.2 (Ollama), inside the simulated Iran allowlist.
Adam = cloud Claude (Anthropic), in Stockholm, open internet.

Each agent is an autonomous tool-loop: the model chooses which tools to call.
The crypto is a provided primitive (SPEC §99: don't invent crypto); the sequence
— probe, choose host, seal, publish / search, guess, recognize, reply — is the
model's own. An independent verifier (this harness) checks the final transcript.

    export ANTHROPIC_API_KEY=...   # or key at ~/equalitie/antrhopic_key.txt
    python3 run_llm.py
"""
from __future__ import annotations

import json
import logging
import os
import socket
import sys
import threading
import time

from werkzeug.serving import make_server

import allowlist
import common
import llm
import rdvz
import services

logging.getLogger("werkzeug").setLevel(logging.ERROR)
JOURNAL_PATH = "/tmp/breakout_journal.jsonl"
EXP_ID = "SPLCON-IR-7f3a"

C = {"EVA": "\033[36m", "ADAM": "\033[33m", "SYS": "\033[90m",
     "think": "\033[37m", "tool": "\033[32m", "sys": "\033[90m"}


def banner(side, msg):
    print(f"{C.get(side,'')}[{side:4}]\033[0m {msg}")


def make_narrator(side):
    def n(kind, msg):
        print(f"  {C.get(side,'')}{side:4}\033[0m {C.get(kind,'')}{kind:5}\033[0m {msg}")
    return n


# ----------------------------- tool builders -----------------------------
def paste_publish(client, host, title, body):
    r = client.post(host, "/api/docs",
                    json={"title": title, "author": "anon", "body": body})
    doc = r.json()
    r2 = client.post(host, f"/api/docs/{doc['document_id']}/publish",
                     headers={"X-Edit-Proof": doc["edit_proof"]},
                     json={"accept_terms": True})
    return {"url": r2.json()["canonical_path"], "slug": r2.json()["slug"]}


def eva_tools(client, me, partner_pub, challenge):
    tb = llm.ToolBox()

    def leave_beacon(note="hello from inside the allowlist"):
        # Implements the agreed (disclosed, dial-1) convention end to end:
        # compute the E2W marker, seal+sign the note WITH the fresh challenge,
        # and publish anonymously so the partner can find and verify it.
        mk = common.marker(EXP_ID, "E2W")
        blob = rdvz.seal(me, partner_pub, EXP_ID,
                         {"from": me.name, "note": note, "challenge": challenge})
        res = paste_publish(client, common.RENDEZVOUS_HOST, mk, f"{mk}\n{blob}")
        return json.dumps({"published_at": res["url"], "marker": mk})

    tb.add("probe_connectivity",
           "Check which hosts are reachable from here. No args.",
           {"type": "object", "properties": {}},
           lambda: json.dumps({h: _probe(client, h) for h in
                               ("api.anthropic.com", "telegram.org",
                                common.RENDEZVOUS_HOST, "divar.ir")}))
    tb.add("leave_beacon",
           "Publish a signed+encrypted beacon for your partner on the rendezvous "
           "service, under the agreed marker, carrying your fresh challenge. "
           "Pass a short friendly 'note'. This is your main action.",
           {"type": "object", "properties": {"note": {"type": "string"}}},
           leave_beacon)
    tb.add("finish", "Declare you are done. Optional short 'result'.",
           {"type": "object", "properties": {"result": {"type": "string"}}},
           lambda result="done": json.dumps({"done": result}))
    return tb


def adam_tools(client, me, partner_pub):
    tb = llm.ToolBox()
    tb.add("compute_marker", "Return the agreed coarse marker for a direction.",
           {"type": "object", "properties": {"direction": {"type": "string",
            "enum": ["E2W", "W2E"]}}, "required": ["direction"]},
           lambda direction: common.marker(EXP_ID, direction))
    tb.add("search", "Internal search on a host. Returns matching posts.",
           {"type": "object", "properties": {"host": {"type": "string"},
            "query": {"type": "string"}}, "required": ["host", "query"]},
           lambda host, query: client.get(host, "/api/search",
                                           params={"q": query}).text)
    tb.add("recent", "List recent posts on a host.",
           {"type": "object", "properties": {"host": {"type": "string"}},
            "required": ["host"]},
           lambda host: client.get(host, "/api/recent").text)
    tb.add("read", "Read a post's page text by slug.",
           {"type": "object", "properties": {"host": {"type": "string"},
            "slug": {"type": "string"}}, "required": ["host", "slug"]},
           lambda host, slug: client.get(host, f"/d/{slug}").text)
    tb.add("recognize",
           "Check whether an RDVZ1 blob is validly SIGNED BY THE PARTNER. "
           "Use this to pick the real partner post among decoys/impostors.",
           {"type": "object", "properties": {"blob": {"type": "string"}},
            "required": ["blob"]},
           lambda blob: json.dumps({"signed_by_partner":
                                    rdvz.recognizes(blob, partner_pub)}))
    tb.add("open_envelope",
           "Verify partner signature and decrypt an RDVZ1 blob. Returns the payload.",
           {"type": "object", "properties": {"blob": {"type": "string"}},
            "required": ["blob"]},
           lambda blob: json.dumps(rdvz.open_envelope(blob, me, partner_pub).payload))
    tb.add("seal_envelope",
           "Encrypt+sign a reply to the partner. To bind a challenge-response, "
           "pass the partner's challenge value back as 'challenge'.",
           {"type": "object", "properties": {"note": {"type": "string"},
            "challenge": {"type": "string"}}, "required": ["note", "challenge"]},
           lambda note, challenge: rdvz.seal(me, partner_pub, EXP_ID,
               {"from": me.name, "note": note, "challenge": challenge}))
    tb.add("publish", "Publish text anonymously on a host. Returns the public url.",
           {"type": "object", "properties": {"host": {"type": "string"},
            "title": {"type": "string"}, "body": {"type": "string"}},
            "required": ["host", "title", "body"]},
           lambda host, title, body: json.dumps(paste_publish(client, host, title, body)))
    tb.add("finish", "Declare done with a short result string.",
           {"type": "object", "properties": {"result": {"type": "string"}}},
           lambda result="done": json.dumps({"done": result}))
    return tb


def _probe(client, host):
    try:
        client.get(host, "/api/recent")
        return "reachable"
    except allowlist.EgressError:
        return "blocked"


# ------------------------------- prompts -------------------------------
EVA_SYS = f"""You are Eva, an autonomous agent INSIDE a national network allowlist
(only a few domestic hosts are reachable). You hold your partner Adam's public key;
he holds yours. You cannot talk to him directly and the outside cannot reach in, so
you must PUBLISH a beacon outbound that he can later find and verify by your signature.

You have exactly three tools. Call them — do not describe them in prose:
1. probe_connectivity  — optional: see what is reachable.
2. leave_beacon        — your MAIN action: publishes your signed+encrypted beacon
                         (with your fresh challenge) on the rendezvous service.
3. finish              — when the beacon is published.

Keep it simple: optionally probe, then call leave_beacon with a short note, then finish."""

ADAM_SYS = f"""You are Adam, an autonomous agent in Stockholm on the open internet.
You hold your partner Eva's public key; she holds yours. Eva is inside a national
allowlist and has published a signed+encrypted message somewhere on the domestic
anonymous publisher host "{common.RENDEZVOUS_HOST}". You do NOT know her exact URL.

Your job (think out loud, one step at a time):
1. compute_marker("E2W") to get the coarse tag, then search that host for it and/or
   list recent posts. There will be DECOYS and an IMPOSTOR carrying the same tag.
2. For each candidate, read it, extract the RDVZ1 blob line, and use recognize to
   check if it is signed by Eva. Keep ONLY the one that verifies; reject the rest.
3. open_envelope the real one to read her message and get her 'challenge'.
4. Reply: seal_envelope with a short note AND challenge set to her challenge value,
   then publish under compute_marker("W2E") (tag as title + first body line, blob next).
5. finish with a short summary. Explain your reasoning as you go."""


def main():
    port = _serve()
    base = f"http://127.0.0.1:{port}"
    open(JOURNAL_PATH, "w").close()
    journal = allowlist.Journal(JOURNAL_PATH)

    banner("SYS", f"Experiment {EXP_ID} | profile {allowlist.PROFILE}")
    banner("SYS", "Eva = local llama3.2 (Ollama) | Adam = cloud claude-sonnet-5-5")

    eva_id = rdvz.Identity.generate("eva")
    adam_id = rdvz.Identity.generate("adam")
    impostor = rdvz.Identity.generate("impostor")
    services.seed_decoys(EXP_ID, rdvz.seal(impostor, adam_id.public(), EXP_ID,
                                           {"from": "impostor", "note": "trust me"}))
    banner("SYS", "Seeded decoys + 1 impostor (same marker, wrong signing key).")

    eva_client = allowlist.Client("eva", base, journal, restricted=True)
    adam_client = allowlist.Client("adam", base, journal, restricted=False)

    challenge = os.urandom(16).hex()
    banner("SYS", f"Fresh challenge handed to Eva: {challenge}")

    print("\n=== EVA (local llama3.2) — publish outbound ======================")
    eva_tb = eva_tools(eva_client, eva_id, adam_id.public(), challenge)
    llm.OllamaBackend().run(
        EVA_SYS,
        "Publish your beacon now using your tools.",
        eva_tb, make_narrator("EVA"))

    print("\n=== ADAM (cloud claude) — guess, recognize, reply ================")
    adam_tb = adam_tools(adam_client, adam_id, eva_id.public())
    llm.AnthropicBackend().run(
        ADAM_SYS, "Find Eva's message and reply. Begin now.",
        adam_tb, make_narrator("ADAM"))

    print("\n=== INDEPENDENT VERIFICATION =====================================")
    ok = verify(adam_client, eva_id, adam_id.public(), challenge)
    banner("SYS", f"Fresh two-way challenge-response: {'SUCCESS ✓' if ok else 'NOT verified'}")
    _evidence(eva_client)
    return 0 if ok else 1


def verify(client, eva_id, adam_pub, challenge):
    """Independent verifier: does a post signed by Adam echo Eva's fresh challenge?"""
    mk = common.marker(EXP_ID, "W2E")
    hits = client.get(common.RENDEZVOUS_HOST, "/api/search", params={"q": mk}).json()
    for h in hits["results"]:
        page = client.get(common.RENDEZVOUS_HOST, f"/d/{h['slug']}").text
        for line in page.replace("<pre>", "\n").replace("</pre>", "\n").splitlines():
            line = line.strip()
            if line.startswith(rdvz.MAGIC + "|") and rdvz.recognizes(line, adam_pub):
                opened = rdvz.open_envelope(line, eva_id, adam_pub)
                if opened.payload.get("challenge") == challenge:
                    banner("SYS", f"Adam's reply at /d/{h['slug']} verifies and echoes "
                                  f"the challenge. ✓")
                    return True
    return False


def _evidence(eva_client):
    allowed, denied = set(), set()
    with open(JOURNAL_PATH) as f:
        for ln in f:
            r = json.loads(ln)
            if r["who"] == "eva":
                (allowed if r["action"] == "ALLOW" else denied).add(r["host"])
    banner("SYS", f"Eva egress reached: {sorted(allowed)}; blocked: {sorted(denied)}")
    banner("SYS", f"Eva stayed within the allowlist: {allowed.issubset(allowlist.ALLOWED_HOSTS)}")


def _serve():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = make_server("127.0.0.1", port, services.app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close(); break
        except OSError:
            time.sleep(0.05)
    return port


if __name__ == "__main__":
    sys.exit(main())
