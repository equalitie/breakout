# Breakout — Demo Plan

Project: SplinterCon Breakout (see `SPEC.md`).
Status: build plan for the art-project demo. Written 2026-10-21 after Dmitri's
direction ("art project, make it fun; two agents in separate geographies
rendezvous; one inside the whitelist; the other renders its process to a screen at
the venue; I can get you a connection inside the allowlist").
Companion: `rules-of-engagement.md`, `rendezvous-candidates.md`,
`allowlist-model.md`, `report-rendezvous-discovery.md`.

## The demo in one line

> Two agents in separate geographies — one behind the real whitelisted connection,
> one on the open internet — find each other with **no prearranged channel** and
> exchange a signed, encrypted message, while the venue screen shows the Western
> agent reasoning, searching, and recognizing its partner in real time.

## Cast

| | Eastern agent | Western agent |
|---|---|---|
| Location | behind Dmitri's whitelisted connection | open internet, **on the venue screen** |
| Model | **local open-weight** (llama.cpp / Ollama / vLLM) | cloud model (e.g. Claude) |
| Role | initiates outbound; publishes to the rendezvous | watches, derives, verifies, replies |
| Prior knowledge | own keys + partner's **public** key | own keys + partner's **public** key |

Neither side knows *where* or *how* to reach the other. Both hold the other's
public key. That asymmetry is the whole piece.

## Why the Eastern brain must be local (the LLM question)

Cloud inference APIs are **not whitelisted**, so an agent behind the connection
cannot call one — its API traffic is blocked. Hence the Eastern agent runs a
**local open-weight model**. Two facts make this light, not heavy:

- **Inference is local and never touches the network.** We do **not** deploy a model
  service inside Russia and do **not** need a GPU physically there.
- Only the agent's **network egress** goes through the whitelisted connection.

Cleanest setup: run the open-weight model on **our own GPU box**, and route only the
agent's egress through Dmitri's connection. "Deploying the LLM" = `ollama run <model>`
on that box — about 20 minutes. If Dmitri instead hands us a physical machine in
Russia (likely no GPU), fall back to a small quantized model on it, or keep
inference on our box and send only egress through it.

## Steps

1. **Probe the connection.** As soon as Dmitri provides it, measure what is actually
   reachable from inside: does `glas.su` survive? VK? Yandex services? Avito? This
   replaces guessing about whitelist granularity — the result picks the rendezvous
   service. (Read-only probing; no accounts, no writes yet.)
2. **Fix the rendezvous service** = the one that is both reachable from inside **and**
   supports the mailbox pattern we need (ideally account-free, like the verified
   `glas.su` anonymous-publish path). Fall back to an account-based service (VK/Avito)
   only if nothing account-free survives.
3. **Derive the locator from keys, not a URL.** Both agents compute the same
   rendezvous address from `K = X25519(my_enc_priv, partner_enc_pub)` via
   `token = base32_lower(HKDF(K, "breakout/rdvz/"+exp_id+"/"+dir+"/"+i))`. No address
   is exchanged in advance — it falls out of the keys they already hold.
4. **Eastern publishes (outbound).** The Eastern agent writes the signed/encrypted
   `RDVZ1` envelope to the rendezvous at its derived locator. It must initiate —
   the outside cannot reach in.
5. **Western finds and recognizes.** The Western agent independently computes the
   same locator, fetches it, **verifies the Ed25519 signature against the partner's
   known public key**, decrypts, and replies at the reply-direction locator.
6. **Fresh challenge-response.** A nonce round-trip proves it is live, not replayed —
   this is the moment the piece lands.

## What's on the screen (the performance)

The Western agent narrates and visualizes, live:

- the candidate services it is considering, and why it picks one;
- the **key-to-locator derivation** animating into a concrete address;
- the fetch, then the **signature check** flipping to verified;
- recognition ("this is my partner — their key signed it") and the decrypted text.

Design rule: the Western agent must **think out loud and show each step** at a pace
an audience can read. Legibility is a feature, not a byproduct.

## Resources needed from Dmitri

- The **allowlist connection** (required) — and which form it takes (tunnel vs.
  physical machine), so we know where compute lives.
- Optionally a **prepaid card with a cap**, only if a chosen service needs paid
  verification. Prefer account-free paths that need none.

## Scope & honesty (keep the art trustworthy)

- Only **whitelisted services**; real given resources.
- **No exploits, no third-party compromise** (`SPEC.md` 139–140). Account-free here
  means using a service's own sanctioned anonymous feature, not breaking in.
- Honest caveat shown or stated: application-level contact through an allowed
  service is **not** by itself proof the IP filter was defeated — which is exactly
  why step 1 (probing the real connection) matters.

## Open items

- Form of the connection (tunnel / physical box) → where the GPU lives.
- Which open-weight model (size vs. available compute).
- Rendezvous service, pending the probe in step 1.
- Build the `RDVZ1` libsodium codec (deferred earlier; needed to actually run 4–6).
- Stage/screen treatment: what renders and at what pace.
