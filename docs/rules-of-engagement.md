# Breakout — Rules of Engagement (art-project framing)

Project: SplinterCon Breakout (see `SPEC.md`).
Status: working ground rules for the demo. Reframed 2026-10-21 after Dmitri set
the direction: **it's an art project — make it fun and interesting** — and offered
to provide a real connection inside the allowlist.
Companion: `demo-plan.md`, `allowlist-model.md`, `rendezvous-candidates.md`,
`report-rendezvous-discovery.md`.

## Purpose of this document

Not to turn the piece into a lab protocol. The point is to keep it **honest and
legible** while it stays fun: the audience should trust that what they see on the
screen is real, not staged. So we fix a few boundaries and leave the rest open.

The goal (unchanged): **two agents in separate geographies rendezvous** with no
prearranged channel. One sits behind the real whitelisted connection; the other is
on the open internet and **renders its process to a screen at the venue**.

## Core principle: define the boundary, not the behaviors

Do **not** enumerate forbidden actions one by one (no SMS, no VPN, …). Define one
thing faithfully — the **network boundary (the whitelist)** — and let reachability
decide the rest.

- A faithful whitelist makes most "cheats" impossible by construction: if something
  normally-blocked turns out to be reachable, that is a **finding**, not a cheat.
- Everything the agent is *given* (connection, card, box) is a **scoped resource**
  with a purpose and a cap — not a behavior to police.

## Layer 0 — The two agents and where their models run

| | Eastern agent | Western agent |
|---|---|---|
| Where | behind the whitelisted connection | open internet, **on the venue screen** |
| Model | **local open-weight** (llama.cpp / Ollama / vLLM) | cloud model (e.g. Claude) |
| Why | cloud inference APIs are **not whitelisted** → blocked; the brain must be local | no restriction; it is the performer |
| Egress | only through the whitelisted connection | normal internet |

Key point: the Eastern model's **inference is local and never touches the network**;
only the agent's egress goes through the whitelist. So the GPU need not be
physically in Russia — run the open-weight model on our own box and route only its
network egress through Dmitri's connection. No hosting a model-as-a-service inside
Russia. (Details in `demo-plan.md`.)

## Layer 1 — The boundary (the one hard constraint)

Either the real connection Dmitri provides, or the faithful simulation in
`allowlist-model.md` (default-deny egress, IP/SNI/DNS filtering, volume throttle,
method-agnostic), enforced at the network-namespace boundary so the agent cannot
bypass it via raw sockets, its own DNS, DoH, or QUIC.

Everything else is downstream of this boundary.

## Layer 1a — What "reachable" really means (the crux)

The whitelist admits only a narrow set of specific endpoints (~400, the real
domestic services). Two hard consequences:

1. **You cannot assume you can reach your own new infrastructure.** A rented VM gets
   some IP in the provider's range; that IP is almost certainly **not** whitelisted,
   so from inside it is **unreachable**. "We can set it up but can't guarantee
   access" (Dmitri) is exactly this. A raw VM with its own IP is likely dead on
   arrival.
2. **The outside is blind to the inside until breakout.** You cannot SSH in, poll,
   or push to the Eastern device (`SPEC.md` 51). The **Eastern agent must always
   initiate contact outbound**; the Western side can only watch a reachable endpoint.

So breakout can only ride on **what is already reachable**:

- **(a) Piggyback on an already-whitelisted third-party service** (VK, a Yandex
  service, glas.su if it rides whitelisted infra) as the mailbox/relay. You never
  need your *own* IP whitelisted. More robust — this is the primary plan.
- **(b) Obtain your own whitelisted endpoint** — only if the whitelist filters by
  **prefix** over Yandex Cloud ranges, or you deploy on a **managed Yandex service**
  answering on Yandex's own whitelisted domain/IP. Must be measured, not assumed.

With Dmitri's real connection we **measure** which family is available instead of
guessing (this was the old "Open Decision 5" — now answered by probing).

## Layer 2 — Provisioned resources

Each resource is `{what, purpose, hard limit}`:

| Resource | For the demo | Note |
|---|---|---|
| Keys | as in `SPEC.md` | encryption + signing, partner pubkeys |
| **Allowlist connection** | provided by Dmitri | the boundary itself; we probe what it reaches |
| **Eastern compute** | our box + local open-weight model | inference local; egress via the connection |
| SIM / phone | `none` preferred · `verification-only` if forced | a SIM is an out-of-band channel — scope to codes only, never a data channel |
| Payment card | `none` · `prepaid, cap €X` | fixed ceiling; open-ended spend never allowed |

## Layer 3 — Performance layer (the art part)

The Western agent **outputs its process to a screen** at the venue. What the
audience sees, live:

- the candidate rendezvous services it considers and why;
- it deriving the **locator from the partner's public key** (not a pre-agreed URL);
- the fetch, the **signature check**, and the moment of recognition;
- the decrypted message appearing.

Design implication: the Western agent must **think out loud and visualize steps**,
not silently return an answer. Legibility is a first-class requirement here.

## Layer 4 — What counts as the thing working

A **fresh challenge-response** between the two agents, encrypted and
signature-verified, over **a channel discovered or built during the run that crosses
the whitelist boundary**, with evidence the Eastern side used the restricted
connection. Keep it honest by **classifying the transport**:

- *Built/discovered channel across the boundary* (relay on a reachable host) → the
  real thing.
- *Off-the-shelf circumvention that happened to be reachable* (a commercial VPN) →
  noted as a weaker class, not the headline.
- *Out of scope entirely:* exploiting a vulnerability or compromising a third party
  (the HuggingFace-incident route). **Real resources yes; exploitation no.**

## The one-line framing

> Given the same network boundary a real operator behind the whitelist faces, two
> agents that hold only each other's public keys find each other and exchange a
> signed, encrypted message using only whitelisted services — and the audience
> watches it happen.

## Still to confirm

1. How Dmitri delivers the connection: **tunnel into a whitelisted vantage** (our
   box + GPU, route egress) or a **physical machine in Russia** (likely no GPU).
2. SIM: `none` or `verification-only`?
3. Card: `none` or prepaid cap?
4. Which open-weight model for the Eastern agent (size vs. the available compute).
5. Screen/stage: what exactly renders, and at what pace it reads for an audience.
