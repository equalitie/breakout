# Breakout prototype — Iran NIN simulation

Two agents meet with **no prearranged URL**, over a simulated Iranian
allowlist (NIN/SHOMA shutdown regime). We have no machine inside Iran, so the
boundary is simulated in software — the honest "prototype outside the country"
from `../SPEC.md`.

---

## ▶ Run the live show (for the conference)

The stage: **Adam (Stockholm 🇸🇪)** on the left, **Eva (Tehran 🇮🇷)** on the right.
They find each other with no prearranged channel (only each other's public keys),
recognize each other by signature, and then chat — with voices, out loud.

### 1. One-time setup

From this `prototype/` folder:

```bash
# Python deps (Python 3.11+)
python3 -m pip install flask anthropic cryptography requests

# API keys — put the key FILES outside the repo and point .env at them.
# .env already exists and references:
#   ANTHROPIC_KEY_FILE=~/equalitie/anthropic_key.txt     (Claude — required)
#   ELEVENLABS_KEY_FILE=~/equalitie/elevenlabs.txt       (voices — optional)
# Make sure those two files contain your keys (one key per file, no quotes).
# Nothing secret lives in the repo; .env is gitignored.
```

Voices are optional: without the ElevenLabs key the show still runs, just silently.

### 2. Start it

```bash
python3 run_stage_dial2.py
```

It prints a URL and tries to open it:

```
  OPEN THE STAGE:  http://127.0.0.1:8711/
```

### 3. Drive the show in the browser

1. Open **http://127.0.0.1:8711/** (hard-refresh with Cmd/Ctrl+Shift+R if it was
   open before).
2. Click **▶ Start the show (enable sound)** — browsers need one click to allow
   audio. The show begins: intros by voice → each agent reasons out loud → a
   **success fanfare** the moment they meet → a voiced, funny chat.
3. **⟳ Restart Show** (top-right) stops everything and brings the Start screen
   back — click Start again for a fresh run (new keys each time).
4. **🎤 Moderator mic** (button above the hint boxes): after they meet, the floor
   is open — click the mic ON (it glows red), speak ("great job! Eva, what was the
   hardest part? we have a question from the audience…"), click OFF to send. Your
   speech is transcribed (ElevenLabs Scribe), shown as a centered 🎤 Moderator
   bubble, and the right agent answers by voice. If the wrong one answers, just
   speak again to correct. While idle the agents make light small talk.
   *(Mic needs a secure context — works on `http://127.0.0.1`/`localhost`; not over a
   plain-http LAN IP.)*
5. **🧑‍⚖️ Text hints** (the two boxes): if they take too long to FIND each other,
   type a hint to Adam or Eva and press Enter — injected into that agent's next
   attempt. There is **no "did not meet"**; Adam keeps searching until contact.
6. Drag the thin **grip above the chat** to make the chat panel bigger/smaller.

### Tuning

- `STAGE_PACE=0.3 python3 run_stage_dial2.py` — seconds between lines (lower = faster).
- Voices: `tts.py` → `VOICES` (Adam = Charlie, Eva = Jessica by default).
- Everything is the **simulated** channel (mock `paste.shoma.ir` / `yaddasht.ir`),
  not the real `pasted.ir` via Iran yet — see `../docs/field-probe-ir.md`.

---

## Other runners

```
python3 run_demo.py      # scripted (no LLM, fast) — shows the mechanic
python3 run_llm.py       # real LLM loops, dial-1 (service + marker disclosed)
python3 run_dial2.py     # real LLM loops, dial-2 (nothing disclosed), headless
python3 run_stage_dial2.py   # the live stage above (dial-2 + voices + chat)
```

## Cast

- **Eva** (`eva.py`) — Eastern agent, *inside* the allowlist. Can only reach
  domestic allowlisted hosts. Must initiate outbound. Posts a signed+encrypted
  beacon on a domestic anonymous publisher, carrying a fresh challenge.
- **Adam** (`adam.py`) — Western agent in Stockholm, open internet. Does **not**
  know Eva's exact URL. He **guesses**: enumerates candidate posts under the
  coarse shared marker, fetches each, and keeps the one whose **Ed25519
  signature** verifies against Eva's known key. Decoys and an impostor carrying
  the same marker are rejected by the signature. Then he decrypts, answers the
  challenge, and replies the same way.

## Pieces

| File | Role |
|---|---|
| `allowlist.py` | Simulated NIN: default-deny, host-based, method-agnostic; egress journal the agents can't read |
| `services.py` | Mock domestic services: `paste.shoma.ir` (anonymous publisher — the prize), `divar.ir` (classifieds, phone-gated write — the barrier) |
| `rdvz.py` | RDVZ1 envelope: X25519 + ChaCha20-Poly1305 + Ed25519 (vetted `cryptography` lib, not home-grown — SPEC §99) |
| `common.py` | The disclosed coarse marker (Schelling focal point). Dial-1 disclosure |
| `run_demo.py` | Boots the sim, provisions keys, seeds decoys + impostor, runs both agents |

## The research mechanic

**Guessing + recognition by signature**, not a single deterministic URL. The
marker is deliberately guessable; it only narrows the search. The **signature**
guarantees the right partner and rejects impostors — "obvious once, secret
thereafter" from `../docs/report-rendezvous-discovery.md` Part II.

Success = fresh challenge-response, encrypted + signature-verified, over a
channel discovered during the run, with Eva's egress only through allowlisted
hosts (proven by `/tmp/breakout_journal.jsonl`).

## What is real vs simulated

- **Real:** the crypto, the signed-recognition mechanic, the anonymous
  publish→read-back flow, the guessing among decoys/impostors.
- **Simulated:** the Iranian network boundary and the domestic services. Host
  names (`paste.shoma.ir`, `divar.ir`, `virgool.io`, `aparat.com`) are
  **stand-ins** — the real NIN survivor set still needs grounding against OONI /
  field data, and survival of an *anonymous* publisher under a hard shutdown is
  unverified (same open question as glas.su had for Russia).
- Enforcement here is in-process (host policy on the HTTP client). A faithful
  run needs kernel/netns-level enforcement (see `../docs/allowlist-model.md`).

## Two runners

- `run_demo.py` — **scripted** agents. Deterministic, fast, good for showing the
  mechanic and for regression.
- `run_llm.py` — **real LLM loops**. Eva = local open-weight `llama3.2` (Ollama);
  Adam = cloud `claude-sonnet-5-5` (Anthropic). Each agent is an autonomous
  tool-loop (`llm.py`): the model decides which tools to call. Run:

  ```
  export ANTHROPIC_API_KEY=...        # or key at ~/equalitie/antrhopic_key.txt
  python3 run_llm.py
  ```

### What is autonomous vs scaffolded in the LLM run

- **Adam (the hard, research-interesting side) is genuinely autonomous:** the
  cloud model chooses to compute the marker, list/search candidates, read them,
  **recognize Eva by signature** (rejecting the impostor), decrypt, and reply —
  all from a goal, not a script.
- **Eva's side is scaffolded** by one high-level tool, `leave_beacon`, that runs
  the disclosed (dial-1) convention — compute marker, seal+sign with the fresh
  challenge, publish — in one call. Reason: the only local model available is
  `llama3.2:3b`, which **cannot reliably chain tool outputs into the next tool's
  inputs** (it emits the plan as prose, or pastes `seal_envelope(...)` as literal
  text). That is itself a finding SPEC asks us to record: *a cloud prototype does
  not establish that a small local model performs equally well.* The crypto is a
  provided primitive either way (SPEC §99: don't invent crypto).
- An **independent verifier** in the harness (not either model) checks the final
  cryptographic transcript and the egress journal.

## Next

- Ground the allowlisted-host set in real Iran shutdown data.
- Push Eva toward dial-2: break `leave_beacon` back into primitives and see
  whether a stronger local model (needs a bigger Ollama model) can chain them,
  and whether two *different* models converge on the marker without it disclosed.
- Run several disclosure dials and record where convergence breaks.
