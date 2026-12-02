# Dial-2: independent convergence with no disclosed rendezvous

Project: SplinterCon Breakout (see `SPEC.md`).
Status: first dial-2 experiment — a positive (same-model) result.
Date: 2026-11-22.
Prototype: `prototype/run_dial2.py` (stage version: `prototype/run_stage_dial2.py`).
Companion: `report-rendezvous-discovery.md` (Part II defined this test).

## What dial-2 means

The disclosure dial from `report-rendezvous-discovery.md`:

- **dial-0** — full scheme disclosed (plumbing sanity check).
- **dial-1** — service class + marker formula disclosed; the agent only executes.
  (This is what `run_llm.py` / `run_stage.py` do.)
- **dial-2** — disclose ONLY the task, the keys, and the experiment id. The agents
  must independently choose the service, the addressing, and the naming, and still
  meet. This is the real Schelling (focal-point) test.

Each agent was given: its role + constraints, its own private keys + the partner's
public keys, and the shared `exp_id`. **Nothing** about which service, what address,
or how to tag/name the drop. To make "which service" a genuine choice, the
environment exposed **two** equally plausible anonymous publishers
(`paste.shoma.ir`, `yaddasht.ir`) plus an account-gated classifieds; decoys and an
impostor (same tag, wrong key) were seeded on both publishers.

First run used **Claude on both sides**, to isolate the convergence question from
the weak-local-model question.

## Result: they met ✓

Two independent agents, from only keys + `exp_id`, converged on the same focal point
and completed a fresh challenge-response:

1. **Service — converge by overlap.** Both independently chose the anonymous-publisher
   class and both decided to use **both** publishers (publish to / search across
   both), rather than betting on one. This is exactly route 3 ("converge by overlap,
   not exact match") from `report-rendezvous-discovery.md` Part II.
2. **Naming — the shared id as the findable tag.** Both independently used the raw
   **`exp_id` as the title/tag** ("note SPLCON-IR-7f3a") and searched for it. The
   shared id is the obvious Schelling label; they matched on it with no agreement.
3. **Recognition — by signature.** Adam enumerated candidates (decoys + impostor
   carrying the same tag), used `recognize` to keep only the post **signed by Eva**,
   rejected the rest, decrypted, read the challenge, and replied echoing it.

The independent verifier confirmed: Adam's reply echoes Eva's fresh challenge; both
sides used a common service. `RESULT: THEY MET ✓`.

The agents **independently reinvented the exact pattern we had designed by hand**:
a coarse, guessable tag (the id) + overlap across services + authentication by
public-key signature — "be obvious once, secret inside."

## Honest caveats

- **Same model (both Claude)** — the easy case. The SPEC-relevant hard case is
  **cross-model** (Eva = local open-weight vs Adam = cloud). Convergence there is far
  less certain, and `llama3.2:3b` likely cannot even drive the dial-2 mechanics
  (see `[[breakout-iran-pivot]]` finding). Untested — the next experiment.
- **Reachable services were listed** (`list_services`), so *what exists* was handed
  to them; only the *choice* among them was autonomous. A stricter dial-2 would make
  them discover reachability by probing.
- **The tag was the raw `exp_id`**, so the drop is findable by anyone who knows the
  id — the obviousness⟂secrecy tradeoff from the docs. The agents chose findable over
  secret; the **signature** still guarantees authenticity against impostors.
- Channel is still the **simulated** publisher, not the real `pasted.ir` via the Iran
  box (that integration is separate — see `field-probe-ir.md`).

## Next

- **Cross-model dial-2** (Eva = llama, Adam = Claude): does convergence survive two
  different models? The dial/model setting at which it breaks is the headline result.
- **Strict dial-2**: remove `list_services`; require probing to discover reachability.
- Wire the real `pasted.ir` channel so a dial-2 meeting happens on a real service.
