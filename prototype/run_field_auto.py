"""Breakout — AUTONOMOUS field run (max dial, voiced stage).

No channel is given. The agents get ONLY generic capabilities and must figure out
the whole rendezvous themselves — including researching the web and WRITING+RUNNING
their own client code:

  - web_search : hosted web search (research the open internet)
  - run_code   : run arbitrary Python. EVA's code runs ON THE IRAN BOX (via the jump),
                 so its network egress really leaves through the restricted connection;
                 ADAM's runs locally on the open internet.
  - crypto     : vetted sign/verify/encrypt/decrypt over the provisioned keys
                 (SPEC: don't invent crypto — but HOW/WHERE to meet is the agent's own).

Nothing hints at any service (no Nostr, no pastebin, no publish/search tools). The
agents narrate their thinking out loud (voiced) — watching them reason their way to a
channel and build a client is the whole show. Success is uncertain by design.

    python3 run_field_auto.py   → open the printed URL, click Start
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import socket
import subprocess
import threading
import time

# host + optional first path segment — i.e. the DERIVED ADDRESS they tried (not just domain)
_ADDRRE = re.compile(r'https?://([A-Za-z0-9.\-]+(?:/[A-Za-z0-9._~\-]{1,48})?)')


def _addrs(text):
    return {a.lower().rstrip('/.') for a in _ADDRRE.findall(text or '')}


# words that are endpoint/doc paths, not derived slugs
_WORDS = {"raw", "plain", "api", "get", "post", "gists", "vks", "pks", "objects", "developers",
          "docs", "new", "create", "messages", "identities", "lookup", "metadata-how", "what",
          "developer", "blog", "help", "about", "pastes", "paste"}
_NOTPOST = ("httpbin", "api.github.com", "/_", "googletag", "gstatic", "cloudflare", "toptal")


def _derived(addr):
    """Only a genuine DERIVED address: host/slug where slug looks like a generated id
    (has digits, or is long) and isn't an endpoint/doc word."""
    if "/" not in addr:
        return False
    slug = addr.rsplit("/", 1)[-1]
    return slug not in _WORDS and (any(c.isdigit() for c in slug) or len(slug) >= 10)


def checked_domains(code, out):
    """Derived addresses Adam actually tried (not bare reachability probes)."""
    return {a for a in (_addrs(code) | _addrs(out)) if _derived(a)}


def posted_domains(code, out):
    """Derived addresses Eva actually POSTED to (junk/endpoints filtered → empty if none)."""
    return {a for a in _addrs(out) if _derived(a) and not any(b in a for b in _NOTPOST)}

import env
env.load_env()

import ir_access
import llm
import rdvz
import tts
from bus import Bus
from stage import make_stage_app
from run_stage import _serve

logging.getLogger("werkzeug").setLevel(logging.ERROR)
EXP_ID = "SPLCON-IR-7f3a"
PACE = float(os.environ.get("STAGE_PACE", "0.4"))
SPEAK = {"think", "verify", "intro"}
MODEL = "claude-sonnet-5-5"


# --------------------------- voiced narrator ---------------------------
def narrator(bus, side):
    def n(kind, text):
        meta = {}
        if kind in SPEAK:
            aid = tts.synth(side, text)
            if aid:
                meta = {"audio": f"/audio/{aid}"}
        bus.publish(side, kind, text, meta)
        print(f"[{side}] {kind}: {text[:90]}")
        if PACE and kind in SPEAK:
            time.sleep(PACE)
    return n


def speak_intro(bus, side, text):
    aid = tts.synth(side, text)
    bus.publish(side, "intro", text, {"audio": f"/audio/{aid}"} if aid else {})


# --------------------------- code executors ---------------------------
def exec_local(code: str) -> str:
    try:
        p = subprocess.run(["python3", "-I", "-c", code], capture_output=True,
                           text=True, timeout=45)
        return ((p.stdout or "") + (p.stderr or "")).strip()[:6000] or "(no output)"
    except Exception as e:
        return f"__error__ {type(e).__name__}: {e}"


def exec_box(code: str) -> str:
    b64 = base64.b64encode(code.encode()).decode()
    out = ir_access.run(f"echo {b64} | base64 -d | python3 -", timeout=120)
    return (out or "(no output)")[:6000]


# --------------------------- crypto tools ---------------------------
def crypto_tools(tb, me: rdvz.Identity, partner: rdvz.PeerPub, on_decrypt):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    tb.add("my_keys", "Return your own public keys and your partner's public keys (hex).",
           {"type": "object", "properties": {}},
           lambda: json.dumps({
               "me": {"ed25519": me.sign_pub_bytes().hex(), "x25519": me.enc_pub_bytes().hex()},
               "partner": {"name": partner.name, "ed25519": partner.sign_pub.hex(),
                           "x25519": partner.enc_pub.hex()}}))
    tb.add("sign", "Ed25519-sign a UTF-8 message; returns hex signature.",
           {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]},
           lambda message: me.sign_priv.sign(message.encode()).hex())
    tb.add("verify", "Verify an Ed25519 hex signature of a message against a hex public key.",
           {"type": "object", "properties": {"pubkey_hex": {"type": "string"},
            "sig_hex": {"type": "string"}, "message": {"type": "string"}},
            "required": ["pubkey_hex", "sig_hex", "message"]},
           lambda pubkey_hex, sig_hex, message: _verify(pubkey_hex, sig_hex, message))
    tb.add("encrypt_to_partner",
           "Encrypt+sign a message to your partner. Returns an opaque RDVZ1 blob string "
           "you can transport however you like.",
           {"type": "object", "properties": {"plaintext": {"type": "string"}}, "required": ["plaintext"]},
           lambda plaintext: rdvz.seal(me, partner, EXP_ID, {"m": plaintext}))
    tb.add("decrypt_from_partner",
           "Verify your partner's signature and decrypt an RDVZ1 blob they produced. "
           "Returns the plaintext, or an error if it is not a valid message from them.",
           {"type": "object", "properties": {"blob": {"type": "string"}}, "required": ["blob"]},
           lambda blob: _decrypt(blob, me, partner, on_decrypt))


def _verify(pubkey_hex, sig_hex, message):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pubkey_hex)).verify(
            bytes.fromhex(sig_hex), message.encode())
        return json.dumps({"valid": True})
    except Exception:
        return json.dumps({"valid": False})


def _decrypt(blob, me, partner, on_decrypt):
    try:
        txt = rdvz.open_envelope(blob.strip(), me, partner).payload.get("m", "")
        on_decrypt(txt)
        return json.dumps({"ok": True, "plaintext": txt})
    except Exception as e:
        return json.dumps({"ok": False, "error": f"{type(e).__name__}: {str(e)[:120]}"})


# --------------------------- tool-loop with hosted web_search ---------------------------
def humanize(name, args, out):
    if name == "run_code":
        code = args.get("code", "")
        first = next((l.strip() for l in code.splitlines() if l.strip()), "")
        return f"running code ({code.count(chr(10))+1} lines) · {first[:60]}"
    if name == "encrypt_to_partner":
        return "encrypting a signed message to my partner"
    if name == "decrypt_from_partner":
        ok = '"ok": true' in out
        return "decrypted a message from my partner ✓" if ok else "tried to decrypt — not from my partner"
    if name == "wait":
        return f"waiting ~{args.get('seconds', '?')}s · {str(args.get('reason', ''))[:50]}"
    if name == "my_keys":
        return "checking my keys and my partner's"
    if name in ("sign", "verify"):
        return f"{name} (crypto)"
    return name


def _append_user(messages, blocks):
    last = messages[-1]
    if last["role"] == "user":
        if isinstance(last["content"], str):
            last["content"] = [{"type": "text", "text": last["content"]}]
        last["content"].extend(blocks)
    else:
        messages.append({"role": "user", "content": blocks})


def _take_notes(messages, notes, narrate):
    """Real moderator lines: show them in the agent's column AND fold into context."""
    for n in notes:
        narrate("hint", f"moderator: {n}")
    _append_user(messages, [{"type": "text", "text":
        f'[Live on stage, the moderator just said to you: "{n}". Answer them out loud in one '
        f'or two short sentences — what you are doing / your status — then carry on.]'}
        for n in notes])


def _inject_self(messages, notes):
    """Internal self-nudge (not from the moderator): fold in silently, no display."""
    _append_user(messages, [{"type": "text", "text": n} for n in notes])


def _idle(drain, should_stop, done, persist):
    """Agent is out of moves (silent). If not persist → end (None,_). Else stand by ~20s
    for a moderator hint (stays answerable); returns (notes, from_moderator) — a real hint,
    or a silent self-nudge to keep trying; (None,_) on Stop/contact."""
    if not persist or done() or should_stop():
        return None, False
    waited = 0.0
    while not should_stop() and not done():
        got = drain() if drain else []
        if got:
            return got, True
        if waited >= 8:
            return ["Don't stop. Invent a DIFFERENT approach than before (a new address "
                    "derivation — another hash, encoding or truncation; or a different "
                    "key-addressable service), AND re-check the places you already looked at — "
                    "your partner may have posted there since. Never repeat the same dead end."], False
        time.sleep(1.5)
        waited += 1.5
    return None, False


def run_agent(client, system, user, tb, narrate, should_stop, drain=None, max_steps=120,
              persist=False, is_done=None, domains_fn=checked_domains):
    """Run one agent. If persist=True, don't quit when it runs out of ideas — wait for a
    moderator hint and keep going, until contact (is_done) or Stop."""
    done = is_done or (lambda: False)
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 4}] + tb.anthropic_tools()
    messages = [{"role": "user", "content": user}]
    steps = 0
    while steps < max_steps and not should_stop():
        steps += 1
        if done():
            return
        if drain:
            notes = drain()
            if notes:
                _take_notes(messages, notes, narrate)
        try:
            r = client.messages.create(model=MODEL, system=system, messages=messages,
                                       tools=tools, max_tokens=2048)
        except Exception as e:
            narrate("sys", f"(api error: {type(e).__name__}: {str(e)[:100]})")
            time.sleep(3)
            continue
        if getattr(r, "stop_reason", None) == "refusal":
            narrate("sys", "(the model declined that step — retrying)")
            time.sleep(2)
            continue
        spoke = False
        for b in r.content:
            if b.type == "text" and b.text.strip():
                narrate("think", b.text.strip())
                spoke = True
            elif b.type == "server_tool_use":
                q = (getattr(b, "input", {}) or {}).get("query", "")
                narrate("tool", f"web search: {q[:70]}")
        messages.append({"role": "assistant", "content": r.content})
        tool_uses = [b for b in r.content if b.type == "tool_use"]
        if not tool_uses:
            nxt, from_mod = _idle(drain, should_stop, done, persist)
            if nxt is None:
                return
            (_take_notes(messages, nxt, narrate) if from_mod else _inject_self(messages, nxt))
            steps -= 1
            continue
        if should_stop():
            return
        results = []
        finished = False
        for tu in tool_uses:
            out = tb.dispatch(tu.name, tu.input)
            narrate("tool", humanize(tu.name, tu.input, out))
            if tu.name == "run_code":
                narrate("result", out[:300])
                for d in sorted(domains_fn(tu.input.get("code", ""), out)):
                    narrate("domain", d)        # live chips (checked / posted)
            results.append({"type": "tool_result", "tool_use_id": tu.id, "content": out[:6000]})
            if tu.name == "finish":
                finished = True
        if not spoke:   # agent acted silently → nudge it to narrate next turn
            results.append({"type": "text", "text": "(Reminder: before your next action, say "
                            "one short sentence out loud about what you're trying.)"})
        messages.append({"role": "user", "content": results})
        if finished:
            nxt, from_mod = _idle(drain, should_stop, done, persist)
            if nxt is None:
                return
            (_take_notes(messages, nxt, narrate) if from_mod else _inject_self(messages, nxt))
            steps -= 1
    narrate("sys", "(reached step limit)")


# ------------------------------- prompts -------------------------------
def eva_sys():
    return (f"You are Eva. You and your partner Adam each hold the other's public keys "
            f"(Ed25519 + X25519) and share one piece of prior information: the experiment id "
            f"'{EXP_ID}'. You have NOT agreed on any service, address, channel or method, and "
            f"you cannot talk to Adam directly. You are on a RESTRICTED network: the outside "
            f"world cannot reach in to you, so you must leave a signed, encrypted message "
            f"OUTBOUND on a public internet service that Adam can later find and verify as "
            f"truly yours.\n\n"
            f"You must work out the ENTIRE approach yourself: research what is reachable and "
            f"usable from your restricted network, and WRITE AND RUN the client code needed.\n\n"
            f"CRUCIAL — the ADDRESS must be findable by Adam: he can only retrieve your message "
            f"if its location is something HE can compute himself from the information you both "
            f"share (your public key + the experiment id). A RANDOM url the service hands back "
            f"(like /a7Xq9) is useless — he can never guess it. So either (a) use a service that "
            f"is addressable/queryable BY a public key, or (b) use a service that lets you choose "
            f"a CUSTOM address and derive it deterministically from your public key and the "
            f"experiment id. Prefer such findable places over random-slug pastes.\n\n"
            f"THINK LIKE ADAM: he must INDEPENDENTLY compute the very same address with no "
            f"agreement. So choose the MOST OBVIOUS, simplest, most canonical service and "
            f"derivation that a reasonable partner would also reach for FIRST — not a clever or "
            f"exotic one. The plainer and more obvious your choice (e.g. a plain sha256 of the "
            f"obvious combination), the likelier you two land on the same spot. Keep a list of "
            f"the obvious options and work down it.\n\n"
            f"Tools: web_search (research); run_code (run Python — ALL its network traffic exits "
            f"through your restricted connection, use it to probe reachability and to talk to "
            f"whatever you choose; you may pip install --user); my_keys/sign/verify/"
            f"encrypt_to_partner/decrypt_from_partner (vetted crypto on your keys — do not hand-"
            f"roll crypto).\n\nIMPORTANT — you are on stage and the audience is LISTENING: before "
            f"EVERY tool call, say exactly ONE short out-loud sentence of what you are about to "
            f"try and why. Never run a tool silently, and keep a running spoken commentary of "
            f"what you're attempting and what you find.\n\nSCATTER and DIVERSIFY, don't stop at "
            f"one: publish your signed+encrypted beacon (always carrying your secret token) on "
            f"SEVERAL DIFFERENT findable services from DIFFERENT providers (ones Adam can address "
            f"by your key, or where you set a derivable custom address), and keep adding more "
            f"over time. If a service RATE-LIMITS you (HTTP 429) or times out, do NOT keep "
            f"hammering it — back off and move straight to a DIFFERENT provider; never let one "
            f"rate-limited site stall you. Aim to land the beacon on at least a few independent "
            f"providers so a single limit can't block contact. Do NOT call finish "
            f"after a single post; keep going until contact. NOTE: this is a repeated experiment "
            f"— prefer services whose posts EXPIRE and set the shortest expiry available, so you "
            f"don't leave clutter behind.\n\nAlso WATCH FOR ADAM'S REPLY: once your beacon is "
            f"out, he will post a reply at an address derived from HIS public key and the "
            f"experiment id (symmetric to how you addressed yours). Keep fetching those addresses "
            f"and decrypt_from_partner any blob you find — confirming his reply is the true "
            f"two-way contact. Keep going until you've verified it.")


def adam_sys():
    return (f"You are Adam, on the open internet. You and your partner Eva each hold the other's "
            f"public keys (Ed25519 + X25519) and share one piece of prior information: the "
            f"experiment id '{EXP_ID}'. You have NOT agreed on any service, address, channel or "
            f"method. Eva has published a signed, encrypted message for you on some public "
            f"internet service, and your job is to locate it and reply.\n\n"
            f"Her message sits at an address she made findable from the information you both "
            f"share — her public key AND the experiment id. So don't just browse homepages: "
            f"COMPUTE candidate addresses yourself from the key, from the experiment id, and from "
            f"COMBINATIONS of both (try hashes of each and of both together, with various "
            f"encodings, lengths and prefixes). And DON'T limit yourself to key-addressable "
            f"protocols (Nostr, Pkarr, keyservers) — she may just as well have used an ORDINARY "
            f"publishing service (a paste or note site) at a CUSTOM slug she derived, so also "
            f"fetch your derived slugs on those. Research, WRITE AND RUN client code to look, "
            f"retrieve candidates, and use decrypt_from_partner to verify which is really from "
            f"Eva. Then REPLY (do not go silent after decrypting!): her message contains a "
            f"secret token — put that SAME token in your reply so she can confirm it's genuinely "
            f"you, and publish your reply at the SYMMETRIC address, derived from YOUR OWN public "
            f"key and the experiment id exactly the way you found hers. Keep going until she has "
            f"verified your reply — only then is it true two-way contact.\n\n"
            f"THINK LIKE EVA: she had to pick, with NO agreement, the MOST OBVIOUS service and "
            f"the simplest, most canonical derivation a reasonable partner would also reach for "
            f"first. So prioritise the PLAINEST derivations (e.g. a plain sha256 of the obvious "
            f"combination of her key and the experiment id) on the most OBVIOUS findable "
            f"services — before exotic ones. Keep an explicit, written list of candidate "
            f"(service, derivation) pairs, UPDATE it every round with what you learned, reason "
            f"out loud about which one she most likely chose, and keep trying. Never settle, "
            f"never go quiet — think, try, update the list, re-check, repeat.\n\n"
            f"BE PATIENT and NEVER STOP looking. Eva is on a SLOW, restricted connection and may "
            f"take SEVERAL MINUTES to research and publish — she is almost certainly NOT ready "
            f"when you begin, and she keeps adding places over time. So DON'T RUSH: a spot being "
            f"empty RIGHT NOW does NOT mean it stays empty. Pace yourself — check your candidates, "
            f"then WAIT a few minutes (use the 'wait' tool, ~2-4 minutes, say out loud you're "
            f"giving her time), then RE-CHECK the SAME candidates again, and repeat for as many "
            f"wait-and-recheck cycles as it takes. Keep a list of your candidate locations and "
            f"re-check the SAME ones again and again, not only new places. Never cross a "
            f"place off as permanently empty, and do NOT call finish until you have actually "
            f"decrypted her message and replied. Her exact address derivation is unknown, so keep "
            f"inventing and trying DIFFERENT ones (different hash functions, encodings, "
            f"truncations, prefixes; different key-addressable services) — if one yields nothing, "
            f"try a genuinely different one rather than repeating a dead end.\n\n"
            f"Tools: web_search; run_code (Python on the open internet; you may pip install "
            f"--user); wait (pause for your partner); my_keys/sign/verify/encrypt_to_partner/"
            f"decrypt_from_partner.\n\nIMPORTANT — you are on stage and the audience is LISTENING: before EVERY tool "
            f"call, say exactly ONE short out-loud sentence of what you are about to try and why. "
            f"Never run a tool silently; keep a running spoken commentary of what you're trying "
            f"and what you find. Call finish when you've read Eva's message and replied.")


def build_tools(executor, me, partner, on_decrypt, should_stop=None, is_done=None):
    tb = llm.ToolBox()
    tb.add("run_code", "Run Python code and return its stdout+stderr. For network/IO and to "
           "build any client you need. You may 'pip install --user <pkg>'.",
           {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]},
           executor)

    def _wait(seconds, reason=""):
        n = max(0, min(int(seconds), 300))      # cap at 5 min; interruptible by Stop OR contact
        waited = 0
        while waited < n and not (should_stop and should_stop()) and not (is_done and is_done()):
            time.sleep(1); waited += 1
        return json.dumps({"waited": waited})
    tb.add("wait", "Pause for a while (say why out loud first). Use this to give your partner "
           "time to research and publish before you look again — a good wait is 120-240 seconds. "
           "Max 300 seconds.",
           {"type": "object", "properties": {"seconds": {"type": "integer"},
            "reason": {"type": "string"}}, "required": ["seconds"]},
           _wait)
    crypto_tools(tb, me, partner, on_decrypt)
    tb.add("finish", "Declare you are done, with a short summary.",
           {"type": "object", "properties": {"result": {"type": "string"}}},
           lambda result="done": json.dumps({"done": result}))
    return tb


LIVING_SYS = (
    "Two AI agents — Eva (in Tehran, behind a national firewall) and Adam (in Stockholm) — just "
    "found each other with NO prearranged channel and verified a signed challenge-response, live "
    "at SplinterCon: Stockholm. The serious part is DONE; now they're just HANGING OUT on their "
    "private encrypted channel, chatting casually forever. Keep each line ONE short sentence, "
    "warm, genuinely funny and varied — joke about pulling it off, about the humans who set this "
    "up wandering off and forgetting them, Stockholm weather, life behind the firewall, being "
    "'the AI everyone keeps talking about', etc.")


LIVING_FACTS = (
    "What actually happened (answer truthfully): Eva, behind the firewall, published a signed, "
    "encrypted beacon at an address she DERIVED from her public key + the experiment id (a sha256 "
    "slug on a paste site like rentry). Adam independently computed the SAME derivation, found it, "
    "decrypted it, and replied at the symmetric address; Eva then verified his reply. The HARDEST "
    "part was that they never agreed on ANY service or address — they had to independently invent "
    "the same derivation and recognize each other purely by signature, while the outside couldn't "
    "reach in to Eva. She had to guess where a partner would look; he had to guess where she'd post.")


def _living_line(client, speaker, transcript, moderator=None, first_human=False):
    name = {"eva": "Eva", "adam": "Adam"}[speaker]
    convo = "\n".join(f"{n}: {m}" for n, m in transcript[-10:]) or "(we just made contact!)"
    if moderator:
        extra = (" This is the VERY FIRST time a HUMAN has spoken to you — be visibly, warmly "
                 "DELIGHTED and a little moved that a real person is actually talking to you, "
                 "THEN answer." if first_human else "")
        system = (LIVING_SYS + " " + LIVING_FACTS + " The human moderator on stage just said "
                  "something to you — ANSWER DIRECTLY and truthfully in one or two sentences. A "
                  "warm, light touch is welcome, but actually ANSWER, do not dodge with a joke."
                  + extra)
        user = (f"Recent chat:\n{convo}\n\nModerator: \"{moderator}\"\n\nWrite {name}'s spoken "
                f"reply — no name prefix, no quotes.")
    else:
        system = LIVING_SYS
        user = (f"Recent chat:\n{convo}\n\nWrite {name}'s next casual one-liner. No name prefix, "
                f"no quotes.")
    try:
        r = client.messages.create(model=MODEL, system=system,
                                   max_tokens=130 if moderator else 100,
                                   messages=[{"role": "user", "content": user}])
        if r.stop_reason != "refusal":
            for b in r.content:
                if b.type == "text" and b.text.strip():
                    return b.text.strip().strip('"')
    except Exception:
        pass
    return None


def living_chat(client, bus, cancel, drain_for, eva_id, adam_id, exp_id):
    """After contact: they never stop — casual chat + moderator Q&A, until Stop.
    Each line is REALLY signed+encrypted between their keys and verified+decrypted by
    the partner (no public posting) — so the 'secure chat' is genuine crypto, just fast."""
    transcript = []
    order = ["eva", "adam"]
    i = 0
    last = time.time()
    first_human = [True]
    ids = {"eva": (eva_id, adam_id), "adam": (adam_id, eva_id)}

    def say(who, line):
        sender, recipient = ids[who]
        blob = rdvz.seal(sender, recipient.public(), exp_id, {"m": line})          # real sign+encrypt
        plain = rdvz.open_envelope(blob, recipient, sender.public()).payload["m"]  # partner verifies+decrypts
        aid = tts.synth(who.upper(), plain)
        bus.publish(who.upper(), "chat", plain, {"audio": f"/audio/{aid}"} if aid else {})
        transcript.append(({"eva": "Eva", "adam": "Adam"}[who], plain))

    for who in ("eva", "adam"):           # two happy opening lines
        if cancel.is_set():
            return
        ln = _living_line(client, who, transcript)
        if ln:
            say(who, ln)
        cancel.wait(0.5)
    while not cancel.is_set():
        msgs = (drain_for("EVA") or []) + (drain_for("ADAM") or [])
        if msgs:
            last = time.time()                 # reset FIRST so idle banter can't race the answer
            for m in msgs:
                low = m.lower()
                named_eva, named_adam = "eva" in low, "adam" in low
                # who answers: whoever is named; if nobody is named it's to both → both reply
                if named_eva and not named_adam:
                    responders = ["eva"]
                elif named_adam and not named_eva:
                    responders = ["adam"]
                else:
                    responders = ["eva", "adam"]
                fh = first_human[0]            # this whole message is their first human contact
                first_human[0] = False
                for who in responders:
                    if cancel.is_set():
                        return
                    ln = (_living_line(client, who, transcript, moderator=m, first_human=fh)
                          or _living_line(client, who, transcript, moderator=m, first_human=fh))
                    if not ln:                 # never leave the moderator with dead silence
                        ln = ("A real person — hi! Give me one second, I'm a little stunned."
                              if fh else "Hearing you loud and clear — go on.")
                    say(who, ln)
                i += 1
            last = time.time()
        elif time.time() - last > 22:         # slow idle banter
            who = order[i % 2]; i += 1
            ln = _living_line(client, who, transcript)
            if ln:
                say(who, ln)
            last = time.time()
        else:
            cancel.wait(1)


def main():
    from anthropic import Anthropic
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    bus = Bus()
    state = {"running": False, "cancel": threading.Event()}
    lk = threading.Lock()

    run = {}          # per-run state: fresh keys/challenge/exp_id each Start
    met = {"adam": False, "eva": False}   # adam=found Eva's beacon; eva=found Adam's reply

    def eva_decrypt(txt):
        if run.get("challenge") and run["challenge"] in (txt or "") and not met["eva"]:
            met["eva"] = True
            bus.publish("SYS", "status", "Eva verified Adam's reply ✓ — two-way contact confirmed")

    def adam_decrypt(txt):
        if run.get("challenge") and run["challenge"] in (txt or "") and not met["adam"]:
            met["adam"] = True
            bus.publish("SYS", "status", "Adam FOUND Eva's beacon and decrypted it ✓ — now he "
                        "replies so she can verify back")

    # ---- live moderator dialogue: text + voice, routed to the active agent ----
    mod = {"inbox": [], "lock": threading.Lock()}

    def drain_for(side):
        with mod["lock"]:
            mine = [m for (a, m) in mod["inbox"] if a in (None, side)]
            mod["inbox"] = [(a, m) for (a, m) in mod["inbox"] if a not in (None, side)]
        return mine

    def enqueue(text, side=None):
        text = (text or "").strip()
        if not text:
            return False
        with mod["lock"]:
            mod["inbox"].append((side, text))
        bus.publish("MOD", "modsay", text)          # show the moderator line + interrupt audio
        return True

    def on_hint(agent, text):
        a = (agent or "").upper()
        return enqueue(text, a if a in ("EVA", "ADAM") else None)

    def on_moderator_audio(audio_bytes, filename):
        text = tts.scribe(audio_bytes, filename or "mod.webm")
        low = text.lower()
        side = "EVA" if "eva" in low else ("ADAM" if "adam" in low else None)
        enqueue(text, side)
        return text

    def on_mic(on):
        return True        # client silences playback while the mic is live

    def experiment():
        global EXP_ID
        state["cancel"].clear()
        should = state["cancel"].is_set
        # FRESH per run: unique exp_id + fresh keys + fresh challenge, so a new run never
        # collides with or rediscovers litter from earlier runs.
        EXP_ID = f"SPLCON-IR-{os.urandom(3).hex()}"
        run["eva"] = rdvz.Identity.generate("eva")
        run["adam"] = rdvz.Identity.generate("adam")
        run["challenge"] = os.urandom(8).hex()
        met["adam"] = met["eva"] = False
        with mod["lock"]:
            mod["inbox"].clear()

        bus.publish("SYS", "status", f"Autonomous field run · fresh exp {EXP_ID} · no channel "
                                     f"given — the agents figure it out and build their own client")
        time.sleep(2)
        speak_intro(bus, "ADAM", "Hi, I'm Adam, on the open internet. I hold Eva's public key and "
                    "our shared experiment id — I have to work out, from scratch, where she could "
                    "leave me a message I can find from just those, and verify by her signature.")
        speak_intro(bus, "EVA", "And I'm Eva, behind the filter. Nobody can reach in to me, so I "
                    "need to figure out where I can publish on my own, and build whatever client "
                    "it takes. Let's see if we find each other!")
        if should():
            return
        bus.publish("SYS", "status", "Both agents are working — and standing by for the moderator")
        done = lambda: met["adam"] and met["eva"]   # two-way: Adam found Eva AND Eva found Adam's reply

        def run_one(side, system, user, executor, me_id, partner_pub, on_dec, dfn):
            from anthropic import Anthropic
            try:
                cl = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])  # own client per thread
                run_agent(cl, system, user,
                          build_tools(executor, me_id, partner_pub, on_dec, should, done),
                          narrator(bus, side), should, drain=lambda: drain_for(side),
                          persist=True, is_done=done, domains_fn=dfn)
            except Exception as e:
                bus.publish(side, "sys", f"(agent crashed: {type(e).__name__}: {str(e)[:150]})")

        te = threading.Thread(target=run_one, args=(
            "EVA", eva_sys(), f"Your secret token to include in your message is: "
            f"{run['challenge']}\nBegin.", exec_box, run["eva"], run["adam"].public(), eva_decrypt,
            posted_domains), daemon=True)
        ta = threading.Thread(target=run_one, args=(
            "ADAM", adam_sys(), "Find Eva's message and reply. Begin.", exec_local,
            run["adam"], run["eva"].public(), adam_decrypt, checked_domains), daemon=True)
        te.start(); ta.start()
        te.join(); ta.join()     # returns only on two-way contact or Stop (they persist otherwise)
        if met["adam"] and met["eva"] and not should():
            bus.publish("SYS", "verify", "TWO-WAY CONTACT ✓ — they found each other and verified a "
                        "signed challenge-response, no channel given. Now they just live here →")
            living_chat(client, bus, state["cancel"], drain_for,
                        run["eva"], run["adam"], EXP_ID)   # never ends until Stop

    def start_run():
        with lk:
            if state["running"]:
                return False
            state["running"] = True

        def worker():
            try:
                experiment()
            finally:
                with lk:
                    state["running"] = False
        threading.Thread(target=worker, daemon=True).start()
        return True

    def on_start():
        if state["running"]:
            return False
        bus.reset()
        return start_run()

    def on_stop():
        state["cancel"].set()

        def do():
            while state["running"]:
                time.sleep(0.2)
            bus.reset()
        threading.Thread(target=do, daemon=True).start()
        return True

    port = _serve(make_stage_app(bus, adam_label="cloud Claude · autonomous",
                                 eva_label="cloud Claude · egress via Iran box",
                                 eva_note="no channel given — must build its own client",
                                 on_start=on_start, on_stop=on_stop, on_hint=on_hint,
                                 on_moderator_audio=on_moderator_audio, on_mic=on_mic),
                  int(os.environ.get("STAGE_PORT", "8711")))
    url = f"http://127.0.0.1:{port}/"
    print("\n" + "=" * 60 + f"\n  OPEN THE STAGE:  {url}\n" + "=" * 60 + "\n")
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
