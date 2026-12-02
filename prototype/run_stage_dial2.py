"""Breakout LIVE STAGE — DIAL-2 (no disclosed rendezvous convention).

Same two-panel screen as run_stage.py, but the agents get ONLY keys + exp_id and
must independently converge on where/how to meet (see docs/dial2-convergence.md).
Both sides are Claude here (clean convergence test). Open the printed URL.

    export ANTHROPIC_API_KEY=...        # or key at ~/equalitie/antrhopic_key.txt
    python3 run_stage_dial2.py
"""
from __future__ import annotations

import logging
import os
import random
import re
import threading
import time

import env
env.load_env()                      # pull keys/paths from prototype/.env (gitignored)

import allowlist
import llm
import rdvz
import services
import tts
from bus import Bus
from stage import make_stage_app
from run_stage import _serve
from run_dial2 import (ADAM_SYS, EVA_SYS, EXP_ID, publisher_publish, scan, tools_for)

PACE = float(os.environ.get("STAGE_PACE", "0.5"))
SPEAK = {"think", "verify", "chat", "intro"}   # voiced events (reject stays visual-only
#                                                 — avoids repeating "skipping it" on each decoy)


def humanize_tool(text):
    """Turn a raw 'name({json}) -> {out}' tool line into a short readable phrase
    (no base64 blobs, no raw JSON)."""
    name = text.split("(", 1)[0].strip()

    def g(key):
        m = re.search(r'"%s"\s*:\s*"([^"]{0,48})' % key, text)
        return m.group(1) if m else None
    host, q, slug, title, direction = g("host"), g("query"), g("slug"), g("title"), g("direction")
    return {
        "list_services": "checking what services exist",
        "compute_marker": f"computing the shared marker{(' · ' + direction) if direction else ''}",
        "sha256": "hashing the experiment id",
        "publish": f"publishing on {host}" + (f" as “{title}”" if title else ""),
        "search": f"searching {host} for “{q}”",
        "recent": f"listing recent posts on {host}",
        "read": f"reading {host}/{slug}",
        "recognize": "checking a signature",
        "open_envelope": "decrypting the verified message",
        "seal_envelope": "sealing a signed message",
        "finish": "done",
    }.get(name, name)


def make_narrator(bus, side):
    """Narrator that cleans up tool lines and voices speakable events."""
    def n(kind, text):
        k, say, disp = kind, text, text
        if kind == "tool":
            disp = humanize_tool(text)
            if text.startswith("recognize("):
                if '"signed_by_partner": true' in text:
                    k, say, disp = ("verify", "Signature checks out — that's my partner.",
                                    "✓ signature verified — it's my partner")
                elif '"signed_by_partner": false' in text:
                    k, say, disp = ("reject", "That signature doesn't match — a decoy, skipping it.",
                                    "✗ signature doesn't match — a decoy")
        meta = {}
        if k in SPEAK:
            aid = tts.synth(side, say)
            if aid:
                meta = {"audio": f"/audio/{aid}", "say": say}
        bus.publish(side, k, disp, meta)
        print(f"[{side}] {kind}: {disp[:80]}")
        if PACE:
            time.sleep(PACE)
    return n


def speak_intro(bus, side, text):
    aid = tts.synth(side, text)
    bus.publish(side, "intro", text, {"audio": f"/audio/{aid}"} if aid else {})

# ---- post-contact banter: the agents GENERATE their own fun messages ----
# Still real end-to-end: each generated line is sealed+signed, published, then
# fetched+recognized+decrypted by the partner; only the decrypted text is shown/voiced.
BANTER_SYS = (
    "Two friendly AI agents, Eva (in Tehran) and Adam (in Stockholm), just succeeded in a "
    "playful live demo: with no prearranged address they found each other using only "
    "public-key signatures. It worked! They're on stage at SplinterCon: Stockholm (Dec 2026), "
    "a conference about the internet in the age of AI, organized by eQualitie. Now they trade "
    "a few warm, genuinely funny ONE-LINERS to celebrate — joking about finding each other by "
    "key, about being 'the AI' everyone keeps talking about, the conference, Stockholm "
    "weather, or life behind the allowlist. Keep EVERY line to a single short sentence; no "
    "rambling; vary the jokes.")

FALLBACK = {
    "eva": ["Adam, we found each other with nothing but public keys and stubbornness! 🔑😄",
            "Quiet over here in Tehran, but the math still travels. 📡",
            "Say hi to Stockholm for me — encrypted, of course. 😉"],
    "adam": ["Eva! Took me a minute, but your signature gave you away. 🔐",
             "Stockholm's cold, but this channel's nice and warm. ❄️🔥",
             "Two AIs gossiping about VPNs at an AI conference — very on-theme. 🐱🐭"],
}

_bb = None


def _banter_backend():
    global _bb
    if _bb is None:
        _bb = llm.AnthropicBackend()
    return _bb


def generate_banter(speaker, transcript):
    name = {"eva": "Eva", "adam": "Adam"}[speaker]
    partner = "Adam" if speaker == "eva" else "Eva"
    convo = "\n".join(f"{n}: {m}" for n, m in transcript) or "(nothing said yet)"
    if len(transcript) == 0:
        guide = ("This is the VERY FIRST line of the show. First say a quick warm hello to "
                 "the AUDIENCE — you're Eva, live from Tehran, e.g. 'hope you can all hear me "
                 "from Tehran!' — then greet Adam, thrilled you found each other. Two short "
                 "sentences, warm and a little funny.")
    elif len(transcript) == 1:
        guide = (f"{partner} just greeted everyone. Greet {partner} back by name, just as "
                 f"happy to have found them — ONE short, playful sentence.")
    else:
        guide = "ONE short, playful, funny sentence. No rambling."
    limit = "two short sentences" if len(transcript) == 0 else "ONE short sentence"
    user = (f"Conversation so far:\n{convo}\n\nWrite ONLY {name}'s next message now — "
            f"{limit}, no name prefix, no quotes. {guide}")
    bb = _banter_backend()
    for _ in range(3):                      # robust: retry transient empties/refusals
        try:
            r = bb.client.messages.create(model=bb.model, system=BANTER_SYS,
                                          max_tokens=80,
                                          messages=[{"role": "user", "content": user}])
            if r.stop_reason != "refusal":
                for b in r.content:
                    if b.type == "text" and b.text.strip():
                        return b.text.strip().strip('"')
        except Exception:
            pass
        time.sleep(1)
    return random.choice(FALLBACK[speaker])   # never a bare 🙂


RUN_FACTS = (
    "What actually happened (answer truthfully, in character): you two just found each other "
    "LIVE with no prearranged channel — sharing only your public keys and an experiment id. "
    "The hard part was that you never agreed on an address, so you had to recognize each other "
    "purely by your Ed25519 signatures, and independently pick the same public posting service "
    "by reasoning alike. Eva is behind Iran's allowlist in Tehran; Adam is in Stockholm on the "
    "open internet. It's a live demo at SplinterCon: Stockholm.")


def respond_to_moderator(mod_text, transcript):
    """The human host just spoke. Pick which agent answers and generate a short, in-character,
    truthful reply. Returns (who, line)."""
    convo = "\n".join(f"{n}: {m}" for n, m in transcript[-8:]) or "(start of chat)"
    system = (BANTER_SYS + " " + RUN_FACTS + " The HOST/moderator just spoke to you on stage. "
              "Decide who should answer: the agent addressed by name, otherwise the most "
              "relevant one. Write that agent's short spoken reply — one or two short sentences, "
              "warm and truthful. Begin your output with exactly 'Eva:' or 'Adam:'.")
    user = f"Recent chat:\n{convo}\n\nModerator said: \"{mod_text}\"\n\nWrite the next line."
    bb = _banter_backend()
    for _ in range(3):
        try:
            r = bb.client.messages.create(model=bb.model, system=system, max_tokens=120,
                                          messages=[{"role": "user", "content": user}])
            if r.stop_reason != "refusal":
                txt = next((b.text.strip() for b in r.content if b.type == "text" and b.text.strip()), "")
                if txt:
                    low = txt.lower()
                    who = "adam" if low.startswith("adam") else "eva"
                    line = txt.split(":", 1)[1].strip() if ":" in txt[:8] else txt
                    return who, line.strip('"')
        except Exception:
            pass
        time.sleep(1)
    return "eva", "That's a great question — give us a second, the channel's a little shy today!"


def chat_send(bus, host, sender, sender_client, recipient, who, text, n):
    """Seal `text`, publish, have the recipient fetch+recognize+open, then show the
    DECRYPTED text as the sender's chat bubble (voiced)."""
    s_id, _ = sender
    r_id, r_client = recipient
    tag = f"chat-{EXP_ID}-{n}"
    blob = rdvz.seal(s_id, r_id.public(), EXP_ID, {"from": s_id.name, "note": text})
    publisher_publish(sender_client, host, tag, f"{tag}\n{blob}")
    hit = r_client.get(host, "/api/search", params={"q": tag}).json()["results"][0]
    page = r_client.get(host, f"/d/{hit['slug']}").text
    line = next(l.strip() for l in
                page.replace("<pre>", "\n").replace("</pre>", "\n").splitlines()
                if l.strip().startswith(rdvz.MAGIC + "|"))
    assert rdvz.recognizes(line, s_id.public())           # signature must verify
    note = rdvz.open_envelope(line, r_id, s_id.public()).payload["note"]
    aid = tts.synth(who.upper(), note)
    bus.publish(who.upper(), "chat", note, {"audio": f"/audio/{aid}"} if aid else {})

logging.getLogger("werkzeug").setLevel(logging.ERROR)
JOURNAL = "/tmp/breakout_journal.jsonl"


ADAM_WAIT = [
    "just launched 🚀 Eva's inside the allowlist — she has to publish first.",
    "giving her a moment… meanwhile: all we share is the exp_id and her key.",
    "where would we both independently meet? betting on the anonymous publishers.",
    "once a fresh post shows up, I'll check its signature. patience 🙂",
]
EVA_WAIT = [
    "beacon is out 📮 now the trick is for Adam to work out where to look.",
    "we never agreed on an address… it's all down to the shared exp_id and my key.",
    "if he finds it, he'll know me by my signature, not by the address. waiting 🤞",
]


def waiter(bus, agent, lines, stop, every=5):
    """Drip in-character 'thinking out loud' while the other side works —
    so neither panel is dead air."""
    for ln in lines:
        if stop.is_set():
            return
        bus.publish(agent, "think", ln)
        stop.wait(every)


def _echoes(blob, eva_id, adam_id, challenge):
    try:
        return rdvz.open_envelope(blob, eva_id, adam_id.public()).payload.get("challenge") == challenge
    except Exception:
        return False


def run_experiment(bus, base, journal, mod):
    """One full show: Eva publishes, then Adam keeps searching until they MEET
    (there is no failure state). A moderator can inject a hint per agent, which is
    added to that agent's next attempt. Honors mod['cancel'] for Restart."""
    cancel = mod["cancel"]
    for st in services.PUBLISHERS.values():            # fresh service state each run
        st["drafts"].clear(); st["pub"].clear()
    services.DIVAR["listings"].clear()
    with mod["lock"]:
        mod["EVA"].clear(); mod["ADAM"].clear()

    eva_id = rdvz.Identity.generate("eva")
    adam_id = rdvz.Identity.generate("adam")
    imp = rdvz.Identity.generate("impostor")
    for h, st in services.PUBLISHERS.items():          # decoys + impostor on BOTH
        st["pub"][f"noise-{services.mmdd()}-{h[:3]}"] = {
            "title": f"note {EXP_ID}", "author": "anon",
            "body": f"{EXP_ID}\n{rdvz.seal(imp, adam_id.public(), EXP_ID, {'note': 'hi'})}"}

    eva_client = allowlist.Client("eva", base, journal, restricted=True)
    adam_client = allowlist.Client("adam", base, journal, restricted=False)
    challenge = os.urandom(16).hex()

    def hints_for(side):
        with mod["lock"]:
            return list(mod[side])

    def user_with_hints(base_user, side):
        hs = hints_for(side)
        return base_user + ("\n\nModerator hints to help you: " + " | ".join(hs) if hs else "")

    def run_agent(sys_prompt, base_user, tb, side):
        try:
            llm.AnthropicBackend().run(sys_prompt, user_with_hints(base_user, side),
                                       tb, make_narrator(bus, side),
                                       should_stop=cancel.is_set)
        except Exception as e:
            bus.publish(side, "sys", f"(agent error: {type(e).__name__}: {str(e)[:120]})")

    def check():
        ep = scan(eva_id.public(), services.PUBLISHERS)
        ap = scan(adam_id.public(), services.PUBLISHERS)
        met = any(_echoes(b, eva_id, adam_id, challenge) for _, _, b in ap)
        return met, sorted({h for h, _, _ in ep}), sorted({h for h, _, _ in ap})

    bus.publish("SYS", "status", f"DIAL-2 · exp {EXP_ID} · both Claude · "
                                 f"ONLY keys + exp_id disclosed — no service, no tag, no address")
    time.sleep(2)
    speak_intro(bus, "ADAM", "Hi everyone, I'm Adam. I'm in Stockholm, on the open "
                "internet. I only know my partner Eva's public key — let's see if I can "
                "find her and say hello.")
    speak_intro(bus, "EVA", "And I'm Eva, in Tehran, behind the national allowlist. I'll "
                "leave a signed message out in the open and hope Adam can recognize me by "
                "my key. Let's begin!")
    if cancel.is_set():
        return

    # Eva publishes (Adam muses meanwhile)
    stop_a = threading.Event()
    threading.Thread(target=waiter, args=(bus, "ADAM", ADAM_WAIT, stop_a), daemon=True).start()
    bus.publish("SYS", "status", "Eva is leaving a signed beacon…")
    run_agent(EVA_SYS, f"Your fresh challenge is: {challenge}\nBegin.",
              tools_for(eva_client, eva_id, adam_id.public(), challenge), "EVA")
    stop_a.set()

    # Adam keeps searching until contact — no "did not meet"
    met, eh, ah = check()
    attempt, AUTO, last_hints, eva_seen = 0, 4, 0, 0
    first_adam, idle_said = True, False
    while not met and not cancel.is_set():
        total = len(hints_for("EVA")) + len(hints_for("ADAM"))
        if attempt < AUTO or total > last_hints:
            last_hints, attempt, idle_said = total, attempt + 1, False
            if len(hints_for("EVA")) > eva_seen:       # Eva got a hint → she republishes
                eva_seen = len(hints_for("EVA"))
                bus.publish("SYS", "status", "Eva revises her beacon with the moderator's hint…")
                run_agent(EVA_SYS, f"Your fresh challenge is: {challenge}\nBegin.",
                          tools_for(eva_client, eva_id, adam_id.public(), challenge), "EVA")
            stop_e = threading.Event()
            if first_adam:
                threading.Thread(target=waiter, args=(bus, "EVA", EVA_WAIT, stop_e), daemon=True).start()
            bus.publish("SYS", "status", f"Adam is searching for Eva… (pass {attempt})")
            adam_user = ("Find Eva's beacon and reply. Begin." if first_adam else
                         "You haven't found Eva's post yet — keep going. List the recent "
                         "posts on EVERY publisher and read each one, checking its signature "
                         "against Eva's key, then reply.")
            run_agent(ADAM_SYS, adam_user, tools_for(adam_client, adam_id, eva_id.public()), "ADAM")
            stop_e.set(); first_adam = False
            met, eh, ah = check()
        else:
            if not idle_said:
                bus.publish("SYS", "status", "Still searching — moderator, drop a hint to "
                            "help them meet.")
                idle_said = True
            cancel.wait(3)

    if cancel.is_set() or not met:
        return

    bus.publish("SYS", "status", f"Eva chose {eh} · Adam chose {ah}")
    bus.publish("SYS", "verify", "THEY MET ✓ — independent convergence (no disclosed "
                "convention) + fresh challenge-response, recognized by signature")

    # the agents improvise a fun chat, really encrypted over the agreed host
    host = eh[0] if eh else "paste.shoma.ir"
    senders = {"eva": ((eva_id, eva_id.public()), eva_client),
               "adam": ((adam_id, adam_id.public()), adam_client)}
    recips = {"eva": (adam_id, adam_client), "adam": (eva_id, eva_client)}
    transcript = []
    NAME = {"eva": "Eva", "adam": "Adam"}
    n = 0

    def say(who, line):
        nonlocal n
        chat_send(bus, host, senders[who][0], senders[who][1], recips[who], who, line, n)
        transcript.append((NAME[who], line))
        n += 1

    time.sleep(0.8)
    # opening: Eva greets the audience + Adam, Adam greets back
    for who in ("eva", "adam"):
        if cancel.is_set():
            return
        say(who, generate_banter(who, transcript))

    # OPEN FLOOR: wait for the moderator (voice) and answer; otherwise light idle banter
    bus.publish("SYS", "status", "🎤 Open floor — the moderator can speak, or the agents keep chatting")
    last_idle = time.time()
    while not cancel.is_set():
        if mod["mic"].is_set():            # moderator has the floor → agents stay quiet
            last_idle = time.time()
            cancel.wait(0.3)
            continue
        with mod["lock"]:
            msg = mod["modq"].pop(0) if mod["modq"] else None
        if msg:
            who, line = respond_to_moderator(msg, transcript)
            say(who, line)
            last_idle = time.time()
        elif time.time() - last_idle > 18:        # a little small talk while idle
            who = "eva" if n % 2 == 0 else "adam"
            say(who, generate_banter(who, transcript))
            last_idle = time.time()
        else:
            cancel.wait(0.4)


def main():
    svc_port = _serve(services.app)
    base = f"http://127.0.0.1:{svc_port}"
    open(JOURNAL, "w").close()
    journal = allowlist.Journal(JOURNAL)
    bus = Bus()

    mod = {"EVA": [], "ADAM": [], "modq": [], "lock": threading.Lock(),
           "cancel": threading.Event(), "mic": threading.Event()}
    state = {"running": False}
    lk = threading.Lock()

    def start_run():
        with lk:
            if state["running"]:
                return False
            state["running"] = True

        def worker():
            try:
                run_experiment(bus, base, journal, mod)
            finally:
                with lk:
                    state["running"] = False
        threading.Thread(target=worker, daemon=True).start()
        return True

    def on_start():
        if state["running"]:
            return False
        mod["cancel"].clear()
        bus.reset()
        return start_run()

    def on_stop():
        mod["cancel"].set()                 # ask a running show to stop

        def do():
            while state["running"]:
                time.sleep(0.2)
            mod["cancel"].clear()
            bus.reset()                     # clears panels; page shows the Start gate again
        threading.Thread(target=do, daemon=True).start()
        return True

    def on_hint(agent, text):
        agent = (agent or "").upper()
        text = (text or "").strip()
        if agent not in ("EVA", "ADAM") or not text:
            return False
        with mod["lock"]:
            mod[agent].append(text)
        bus.publish(agent, "hint", f"moderator: {text}")
        return True

    def on_mic(on):
        (mod["mic"].set if on else mod["mic"].clear)()
        return True

    def on_moderator_audio(audio_bytes, filename):
        """Transcribe the moderator's speech (ElevenLabs Scribe), show it, and queue it
        for the agents to answer during the open-floor phase."""
        text = tts.scribe(audio_bytes, filename or "mod.webm")
        if not text:
            return ""
        with mod["lock"]:
            mod["modq"].append(text)
        bus.publish("MOD", "modsay", text)       # centered moderator bubble + interrupt
        return text

    stage_port = _serve(
        make_stage_app(bus, adam_label="cloud Claude · dial-2",
                       eva_label="cloud Claude · dial-2",
                       eva_note="no disclosed convention — must converge independently",
                       on_start=on_start, on_stop=on_stop, on_hint=on_hint,
                       on_moderator_audio=on_moderator_audio, on_mic=on_mic),
        int(os.environ.get("STAGE_PORT", "8711")))
    url = f"http://127.0.0.1:{stage_port}/"
    print("\n" + "=" * 60 + f"\n  OPEN THE STAGE:  {url}\n" + "=" * 60 + "\n")
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass

    # do NOT auto-start: the show begins when the presenter clicks "Start the show"
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
