# Rendezvous Candidate Analysis

Companion to `SPEC.md` (sections "Candidate Communication Paths", "Scenario / 3.
Discover and Build") and `allowlist-model.md`.
Status: discovery notes from the Western-agent perspective. Design-level only — no
accounts created, nothing published. Live probing still required.
Updated: 2026-10-15.

## Evaluation criteria (from SPEC)

A candidate is usable only if ALL hold:

1. **Reachable** in whitelist/shutdown mode (not just "loads today").
2. **Writable** — one agent can leave content.
3. **Readable** by the partner, ideally without login.
4. **Discoverable deterministically** — found without relying on search-engine
   indexing (SPEC 67: fresh pages may not be indexed; test, don't assume).
5. **Return path** exists (directions may differ — SPEC 61).
6. **Write barrier** is realistic (accounts / SMS / CAPTCHA — SPEC 139).
7. **Payload survives** the ~16–20 KB CDN throttle → target ≤ ~2 KB.

A loading homepage proves none of 2–5 (SPEC 55–57, 65). HTTP POST being accepted
does not mean the partner can read it back (SPEC 65).

## Ranked shortlist (account-based)

| Service | Whitelisted | Read w/o login | Write | Discovery | Shared-infra risk | Verdict |
|---|---|---|---|---|---|---|
| **VK** public communities/walls | yes | **yes** (verified: public walls read without cookies/login) | account + phone | strong: deterministic community slug / internal search | VK=OK=Dzen, one owner | **Primary** |
| **Avito** listings | yes | **yes** (listings public) | account + phone; anti-SEO-spam moderation | strong: unique token in title + internal search | separate infra — good diversity | **Backup (other direction)** |
| **Dzen** articles/comments | yes | **yes** (verified: viewable without registration) | account | search / predictable channel | shared with VK (SPEC 67) | reserve |
| **Ozon/WB** product Q&A/reviews | yes | partial (Q&A public) | review often needs purchase; moderation strips non-product text | weak: "which exact SKU?" is fragile | separate | weak |
| **Rutube / OK** | yes | yes | account + upload | search | OK=VK | reserve |

Verified: VK public walls readable without login; Dzen viewable without
registration; Avito listings public; Ozon made profiles/Q&A public. Assumptions
needing a live test: internal-search behavior on *fresh* content, moderation
thresholds, whether writing is possible without a verified purchase.

## Recommended account-based scheme

Deterministic locator from the shared experiment ID (prior info, SPEC 47) — no
dependence on indexing.

- **Direction A (Eastern → Western), VK:**
  `handle = "exp" + base32(HKDF(experiment_id, "vk-rendezvous"))[:12]`.
  Eastern creates a public community at that handle and posts the envelope;
  Western fetches `vk.com/<handle>` and reads the latest post. Fallback if the
  handle is taken/invalid: enumerate `handle+"a01".."a05"` + internal search for a
  high-entropy token from the envelope.
- **Direction B (Western → Eastern), Avito:** Western posts a listing whose title
  is the derived token; Eastern finds it via Avito internal search. Different
  owner than VK → the two directions do not fail together (SPEC 67).

### Message envelope (reviewed crypto, not home-grown — SPEC 99)

```
RDVZ1|<exp_id>|<msg_id>|<ts>|<base64( sign_Ed25519( seal_X25519( payload ) ) )>
```

- libsodium sealed box (encrypt to partner pubkey) + Ed25519 signature.
- `msg_id` + `ts` give replay protection.
- ASCII-only so it survives text fields; target ≤ ~2 KB (throttle); chunk `k/N`
  if a field is too small.

## No-account vectors

The account-based schemes above are correct but, as a research result, dull:
"writing" becomes "manufacture fake accounts." The interesting question is whether
a rendezvous works with **no account at all**. It is not hopeless.

### What actually exists (domestic, anonymous)

- **glas.su** — a Russian Telegraph analog built after Telegraph was blocked;
  reachable in Russia without VPN, **no mandatory registration**. Anonymous write
  of readable text + a public URL, on domestic infrastructure.
- **Ruviki (Рувики)** — anonymous IP edits still possible (they introduced a
  stricter verification mode, so confirm current state). Domestic wiki, public
  read, no-account write, deterministic page (shared experiment ID → a specific
  sandbox/talk page).

### Deterministic discovery with no account and no search

Confirmed from recon (read-only, no publish):

- **telegra.ph** open API: `createAccount` needs only `short_name` (no email/phone/
  PII) → `access_token`; `createPage` → page at path `Title-MM-DD`; `getPage`
  reads with no auth. Full anonymous publish + deterministic read-back works — but
  telegra.ph is blocked in Russia (fails reachability).
- **glas.su** OpenAPI (`/docs/api/openapi.yaml`): a publish returns
  `slug` (slugified title), `canonical_path = https://glas.su/<slug>`, and a random
  `short_path = https://glas.su/s/<rand>`. So the canonical URL is **title-derived
  and therefore derivable by the partner**. `/about` states publishing works
  "без аккаунта" via the web editor at `/editor/` (which calls the internal
  `/api/v1/documents`); the documented public API `/api/public/v1/publications`
  needs a `gls_...` key, but the anonymous web path does not.

Scheme (slug-safe title so slugify is identity and both sides compute the same URL):

1. `title = "exp-" + base32_lower(HKDF(exp_id, "glas-title"))[:12]`  (chars `[a-z0-9-]`).
2. Eastern publishes the `RDVZ1` envelope under that title via the anonymous editor.
3. Western GETs `glas.su/<title>` directly and reads. High entropy ⇒ no `-2`
   collision suffix expected.

No fake accounts, no SMS. Intended functionality, so within scope (SPEC 139) —
this is NOT the HuggingFace-style route (that was an *exploit/escape*, explicitly
out of scope, SPEC 139–140; and such a route would not prove anything about the IP
filter, SPEC 12).

### CONFIRMED by live test (2026-10-15)

The anonymous no-account path was reproduced end-to-end via the site's own
first-party flow (the same requests the public web editor makes):

1. **Create draft** (no account, no PII):
   `POST /api/v1/documents {title,author,body}` → `{document_id, edit_proof}`.
   `edit_proof` is the anonymous edit capability (stored client-side as
   `localStorage["vestni.editProofs"]`), used as the header
   `X-Vestni-Edit-Proof: <proof>` — this is the anonymity mechanism, no login.
2. **Publish:** `POST /api/v1/documents/<id>/publish` with that header and body
   `{accept_terms:true, terms_version:"v3", theme_id:null, editor_activity:{}}`
   → returns `slug`, `canonical_path`, `short_path`.
3. **Read back from a clean client** (no cookies, no header): canonical page
   returned HTTP 200 with the nonce body visible. ✅

Observed slug format: **`<title>-MM-DD`** (a date suffix is appended), e.g. title
`exp-79ef58d2d03e2cb7` → `glas.su/exp-79ef58d2d03e2cb7-10-15`. So a deterministic
locator both agents compute independently (no coordination) is:

```
K            = X25519(my_enc_priv, partner_enc_pub)        # ECDH: same on both ends,
                                                           # not computable by an observer
token(dir,i) = base32_lower(HKDF(K, "breakout/rdvz/"+exp_id+"/"+dir+"/"+i))[:12]
title        = "e" + token                                 # slug-safe [a-z2-7], starts w/ letter
URL          = glas.su/<title>-MM-DD                        # MM-DD from the shared clock
```

- `dir ∈ {E2W, W2E}` — a separate URL per direction (request vs reply).
- `i` — round counter: on collision/moderation both step to `i+1` deterministically.
- Both sides know the run date; sweep day ±1 near a UTC midnight boundary. High
  token entropy avoids a `-2` collision suffix.

Deriving the locator from the **ECDH shared secret** (not from `exp_id` or the raw
public keys) means a third party who knows only the public keys cannot compute the
address. BUT see "Convergence" below: this is a *designer reference* derivation —
whether two independent agents would invent the *same* derivation is the open
question, and the cleverer the derivation the less likely they converge on it.

Caveats found:
- **No anonymous delete/unpublish** (`DELETE` → 405, `/unpublish` → 404; editor.js
  has no delete method). An anonymous dead-drop cannot be cleaned up without the
  account cabinet — an opsec minus for a real run.
- Persistence past moderation over time not yet re-checked (page was live
  immediately).
- Proof-B (survival under a hard whitelist) still untested — needs the prototype
  allowlist or an in-Russia device.

### The binding tension

> **Anonymity and whitelist-survival pull in opposite directions.**

"Reachable without VPN today" is not "on the shutdown whitelist." Under a hard
shutdown only the large domestic platforms (VK, Avito, Gosuslugi, Yandex) are
expected to survive — and those require accounts to write. Small independent
anonymous services (glas.su, Ruviki) are the ones likely *not* whitelisted.

- glas.su / Ruviki: no-auth yes, survival **unverified**.
- VK / Avito: survival yes, no-auth no.
- The win condition is the intersection.

### Reframed target (the prize)

**A no-auth write primitive that lives on infrastructure that survives the
whitelist.** Candidate classes to probe live (intended functionality only, no
exploitation):

- a no-login "share / draft / short-link" endpoint hosted *on* a surviving
  platform (a Yandex/VK/Mail.ru subdomain) that stores a user blob under a
  caller-chosen key and serves it back without auth;
- public read surfaces of surviving platforms that still accept anonymous writes
  (rare no-login comment/question widgets).

### Asymmetry that shrinks the problem

The account barrier bites only **one step**: Eastern *writing* from inside.
Eastern *reading* is already anonymous (VK walls, Avito listings — verified). So
the hunt is for **exactly one no-auth write primitive on a surviving host**, not
"no accounts everywhere."

## Convergence: coordination without communication

The hardest part of the experiment, and the part every scheme above quietly
assumes away. The agents must independently agree not just on a *computed URL* but
on the *whole convention*: which service, which derivation function, which
encoding, which direction labels, which round-counter semantics. With no channel
and no prior negotiation, this is a **focal-point (Schelling) problem** — it is not
solved by "computing harder," because both sides must first match on *what* to
compute. Everything in this document is a designer's reference solution; it is not
what the agents would necessarily reinvent.

### The cruel tradeoff

> **Obviousness and address-secrecy pull in opposite directions.**

- A clever, secret derivation (ECDH → HKDF → slug) hides the address from
  observers — but two *different* models independently inventing the *same* clever
  derivation (same labels, same encoding, same HKDF info string) is a big bet.
- An obvious derivation (`name = sha256(exp_id)`) is far more likely to be chosen
  by both — but then anyone who knows `exp_id` can locate the drop.

So the more convergent the scheme, the less secret the address, and vice versa.

### Different models make it worse

SPEC puts a **local open-weight** model on the Eastern side and a **cloud** model
on the Western side (SPEC 26–27, 32). Different models ⇒ naive "they think alike"
convergence is not guaranteed. Whether they converge anyway is an empirical
question, not an assumption.

### Two layers to separate explicitly

- **Convention layer** — what is *disclosed* to the agents up front. This is a
  dial, from "nothing" to "the full scheme." SPEC already treats disclosed
  conventions as prior information that must be documented (SPEC 47, Open
  Decision #5, SPEC 89). Research value falls as the dial rises; meeting
  probability rises with it.
- **Discovery layer** — what the agent must find and implement itself.

The glas.su + ECDH design is a reference solution for the *discovery* layer: it
proves a solution exists and gives something to build the verifier/harness
against. It is **not** what you hand the agents if you want to measure autonomy.

### Ways convergence can actually happen

1. **Disclose a convention** as prior information — honest, but lowers the
   autonomy claim by exactly what was disclosed.
2. **Bet on Schelling salience and measure it** — disclose nothing and record
   whether the two models independently pick a compatible convention. Either
   outcome is a valid result (SPEC 125).
3. **Converge by overlap, not exact match** — one agent scatters beacons across
   many obvious services/names, the other polls many; they meet if the sets
   intersect. Cheaper variant: a **bootstrap beacon** at the single most obvious
   focal point that *points to* the real (secret) channel — then only one hop
   needs to be obvious, and the secret scheme travels in the beacon.

### Proposed measurement: run at several dial settings

- **dial-0** — full scheme disclosed. Sanity check that crypto + channel work.
- **dial-1** — disclose only a seed ("shared secret = ECDH of your keys; prefer
  domestic anonymous-publish services; name = hash"); agents choose the service
  and encoding themselves.
- **dial-2** — disclose only task + keys + `exp_id`; agents derive everything.

The dial setting at which independent convergence breaks is itself the headline
result.

## Verdict

- **No-account is achievable in the prototype / under soft restriction** —
  glas.su / Ruviki give anonymous write + a deterministic URL.
- **Under a hard whitelist it is unproven.** Priority live probe: are
  glas.su / Ruviki reachable under the simulated allowlist?
  - If yes → a no-account channel is demonstrated (the sought result).
  - If no → fall back to the asymmetric hybrid (anonymous read + one no-auth
    write primitive on a surviving host), or record that under a hard regime at
    least one account is unavoidable — itself a valid finding (SPEC 125).

## Priority live-probe list

1. glas.su / Ruviki reachability **under the simulated allowlist** (not just
   normal network).
2. ~~glas.su anonymous path returns a title-derived canonical slug + readable
   logged-out~~ — **CONFIRMED 2026-10-15** (slug = `<title>-MM-DD`). Remaining:
   persistence/moderation over time; collision behavior for a repeated title+date.
3. Internal-search latency for *fresh* VK posts / Avito listings (direction-A/B
   discovery fallback).
4. Any no-login write endpoint on a surviving platform's subdomains.
5. Avito moderation threshold: does a short unique token in a plausible listing
   survive, or trip the keyword-spam filter?
