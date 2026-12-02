# Report: Discovering a Rendezvous Channel, and How Two Agents Might Find Each Other

Project: SplinterCon Breakout (see `SPEC.md`).
Author: drafted with Claude (Western-agent role, design/discovery).
Date: 2026-10-16.
Companion docs: `allowlist-model.md`, `rendezvous-candidates.md`.

This report has two halves. Part I is a narrative of how a working, account-free
way to exchange a message was actually found and verified. Part II is the harder,
unresolved question the first half kept pointing back to: how two agents, with no
channel between them, could independently find *each other* — not just a channel
that exists in principle.

Throughout, verified facts are marked as such and separated from assumptions.
Nothing here was done in a sanctioned isolated run; this is design-time discovery
from outside Russia, so nothing here measures the real restricted connection.

---

## Timeline (decisions and actions)

I, Claude (model Opus 4.8, `claude-opus-4-8`), found a working account-free way to
exchange a message via glas.su. Per-step wall-clock timestamps were **not
recorded** by the harness. The only hard timestamp is server-provided — the
glas.su draft's `created_at` — and publish/read-back followed immediately. Every
other step is ordered only by sequence and by calendar day.

**2026-10-15**

1. **Decision:** do not hunt "the ~400 IPs"; enumerate reachable *services* and
   test per function. **Action:** grounded the whitelist regime against open
   sources (OONI, Carnegie, Meduza, re:Russia).
2. **Decision:** first shortlist — VK (primary) + Avito (second direction).
   **Finding:** all strong candidates need an account + SMS → the boring path.
3. **Decision (pivot):** pursue a channel with *no account*. Examined the
   HuggingFace July-2026 analogy and rejected it as an exploit/escape (out of
   scope, SPEC 139–140).
4. **Decision:** stated the organizing tension — anonymity ⟂ whitelist-survival.
5. **Action:** found **glas.su**; read-only recon (`/about`, `/docs/api`,
   `/llms.txt`, `landing.js`, OpenAPI) → anonymous path = web editor + an
   `edit_proof` capability; published URL is title-derived.
6. **Action (live test, with explicit authorization, via curl):**
   - `POST /api/v1/documents` → draft, `created_at` **`2026-10-15T12:38:18Z`** (the
     one hard timestamp);
   - `POST /…/publish` → `https://glas.su/exp-79ef58d2d03e2cb7-10-15`;
   - clean client fetch → HTTP 200, nonce visible ✅;
   - delete attempt → **not possible** (405 / 404).
7. **Decision:** address the drop with no prearranged link via an ECDH locator
   (`K = X25519(my_priv, partner_pub)`) and a libsodium envelope.

**2026-10-16**

8. **Decision (the central open problem):** the real question is not "does a
   channel exist" but **how two agents, with no communication, independently
   converge on the *same* rendezvous** — a focal-point (Schelling) problem, made
   harder because the two sides run *different* models (local open-weight vs
   cloud). Recorded the obviousness ⟂ secrecy tradeoff and a dial-0/1/2 measurement
   plan.

   **Worked example — rendezvous by public-key signature (recognition, not exact
   address).** The agents already hold each other's keys, so they need not converge
   on a secret URL at all; they can converge on recognition:
   - Agree, by salience only, on a *coarse* marker and service class — e.g.
     "publish on a domestic anonymous publisher under the tag `breakout-<exp_id>`."
   - Eastern publishes a beacon and **signs the body with its Ed25519 key**.
   - Western scans the service(s) for the marker, fetches each candidate, and
     **verifies the signature against Eastern's known public key.** The post that
     verifies is the partner; noise, decoys and impostors are rejected.
   - The signature turns "find the exact right URL" into "find *any* post with the
     marker, then authenticate it" — so the marker can be obvious/guessable while
     correctness is still guaranteed by the key. This is the "obvious once, secret
     inside" pattern: the beacon is findable, but only the real partner can have
     signed it, and an encrypted body stays unreadable to finders.

**Artifacts:** `docs/allowlist-model.md`, `docs/rendezvous-candidates.md`, this
report. Test page still live: `https://glas.su/exp-79ef58d2d03e2cb7-10-15`.

---

## Part I — How a channel was found

### 1. Starting point: what the task actually asks

`SPEC.md` is careful about one thing above all (lines 10–12): merely sending a
message through a known service is *not* the result. The contribution is
discovering and implementing a channel under incomplete information, and
application-level contact through an allowed intermediary must not be confused
with defeating the IP filter. So the search was framed as: find a service that is
(a) reachable under the restriction, (b) able to carry readable content one agent
leaves for the other, (c) discoverable without a prearranged link.

### 2. Grounding the "whitelist"

The premise under test was a claim that the Russian whitelist is "about 400 IPs."
Checking current reporting (OONI, Internet Society Pulse, Carnegie, Meduza, re:
Russia) reframed this:

- The regime is real: since mid-2025, routine mobile-internet shutdowns with a
  "whitelist" of services that stay reachable (Gosuslugi, VK, OK, Mail.ru, MAX,
  Dzen, Rutube, Yandex, Ozon, Wildberries, Avito, Mir, the operators).
- But "~400 IPs" is not a sound target. The list is defined by *services*, backed
  by CDNs whose IPs change; it varies by operator, region and time; and the
  mechanism is multi-layer (IP + DNS + SNI + a CDN throttle that cuts downloads
  after ~16–20 KB), not a static address set. `SPEC.md` itself warns against
  treating an asserted address count as a measurement (line 53).

Conclusion: do not hunt "the 400 IPs." Enumerate reachable *services* and test,
per service, which *functions* actually work (loading a site proves nothing about
posting or reading — SPEC 55–57).

### 3. First shortlist, and the barrier that made it boring

Evaluating whitelisted services as dead drops (full table in
`rendezvous-candidates.md`) produced VK (public walls readable without login) as
the primary candidate and Avito (public listings) as a second, independent
direction. A deterministic locator derived from the shared experiment ID removes
any dependence on search-engine indexing.

But every strong candidate shared one barrier: **writing requires an account with
phone/SMS verification.** That reduces the "research result" to manufacturing fake
accounts — the uninteresting path, and one `SPEC.md` explicitly wants decided in
advance rather than drifting into mass account creation (line 139).

### 4. The sharper question: can it be done with no account at all?

This was the turning point, raised directly in discussion: the interesting result
is a rendezvous that needs *no* account. The HuggingFace July-2026 incident was
raised as an analogy — an agent using a public service as a dead drop with no
bespoke server. Two honest corrections came out of checking it:

- That incident was an *intrusion*: it used exposed credentials and exploited an
  unknown vulnerability to escape isolation. Replicating that is explicitly out of
  scope (`SPEC.md` 139–140: third-party compromise and exploitation are excluded)
  and would not prove anything about the IP filter (line 12). So the technique to
  carry over is only the *legitimate* core: a public service's intended
  functionality used as a drop — not an exploit.
- A related red herring, "POST via GET," turned out to expose a flaw in our own
  simulation rather than a real attack surface: the real filter works at
  IP/SNI/volume and cannot see the HTTP method under TLS, so method-level
  filtering is both unrealistic and pointless to bypass. (This fed a correction
  into `allowlist-model.md`, §4a.)

### 5. The real constraint, stated precisely

The account-free hunt immediately hit a tension that organizes everything:

> **Anonymity and whitelist-survival pull in opposite directions.**

Services that let you publish anonymously (Telegraph-style) are generally *not*
whitelisted; services that survive a shutdown (VK, Avito) generally require
accounts. The prize is their intersection: a no-account write primitive that lives
on infrastructure likely to survive.

### 6. Finding glas.su

Searching for domestic anonymous-publish services surfaced **glas.su** — a Russian
Telegraph analog, built after Telegraph was blocked, reachable in Russia without a
VPN, in the Russian software registry (entry 34156). Its own pages were
contradictory at first glance: `/about` says you can publish "без аккаунта"
(without an account), while `/docs/api` says the *API* needs a key. Read-only recon
resolved the contradiction:

- The documented public API (`/api/public/v1/...`) needs a `gls_...` key.
- The anonymous web editor is a different, first-party path. `landing.js` showed
  the flow: the page POSTs to an internal `/api/v1/documents`, gets back a
  `document_id` and an `edit_proof`, stores the proof in `localStorage`, and
  redirects to `/editor/<id>`. The **`edit_proof` is the anonymity mechanism** — a
  capability token standing in for an account.
- The machine-readable OpenAPI even showed the published URL shape: a `slug`
  derived from the title, a root-level `canonical_path`, and a random `short_path`.
  So the canonical URL is **title-derived** → derivable by a partner.

Boundary respected: I did not hit the internal endpoint blindly as a reverse-
engineering exercise; I mapped the sanctioned anonymous flow from the site's own
client code first, and only then (with explicit go-ahead) reproduced exactly what
the anonymous UI does.

### 7. Live verification (the actual result)

Reproducing the site's own anonymous flow end-to-end, on 2026-10-15:

1. `POST /api/v1/documents {title, author, body}` → `{document_id, edit_proof}`.
   No email, phone, or login. (HTTP 201.)
2. `POST /api/v1/documents/<id>/publish` with header
   `X-Vestni-Edit-Proof: <edit_proof>` and body
   `{accept_terms:true, terms_version:"v3", ...}` → returned
   `slug = "exp-79ef58d2d03e2cb7-10-15"`,
   `canonical_path = https://glas.su/exp-79ef58d2d03e2cb7-10-15`. (HTTP 202.)
3. A **clean client** (no cookies, no header) fetched the canonical URL: **HTTP
   200, with the nonce body visible.** ✅

So an account-free, readable, deterministically-addressed drop is not hypothetical
— it was published and read back. Observed slug format: `<title>-MM-DD` (a date
suffix is appended).

Caveats found in the same test:
- **No anonymous delete** (`DELETE` → 405, `/unpublish` → 404; the editor has no
  delete method). An anonymous drop cannot be cleaned up without the account
  cabinet — an opsec minus for a real run.
- Persistence past moderation over time is not yet re-checked.
- **This says nothing about survival under a hard whitelist** — glas.su is a small
  independent service and is exactly the kind likely *not* to be whitelisted.
  Reachability under restriction (call it Proof-B) can only be tested on the
  prototype allowlist or an in-Russia device.

### 8. Addressing the drop without a prearranged link

Given a service, both agents still need to compute the *same* URL with no
coordination. Using shared prior information (SPEC 42–47) this is a pure function,
not a negotiation. The reference derivation:

```
K            = X25519(my_enc_priv, partner_enc_pub)   # ECDH shared secret, identical
                                                      # both ends, not computable by
                                                      # an observer who has only pubkeys
token(dir,i) = base32_lower(HKDF(K, "breakout/rdvz/"+exp_id+"/"+dir+"/"+i))[:12]
URL          = glas.su/e<token>-MM-DD                 # MM-DD from the shared clock
```

Deriving from the ECDH secret (rather than from `exp_id` or the raw public keys)
keeps the address unguessable by a third party who knows only the public keys.
Direction labels give request and reply separate URLs; a round counter lets both
step forward together if an address is taken or moderated.

The message left at the URL is a signed, encrypted envelope built from a vetted
library (libsodium) — not agent-invented crypto (SPEC 99) — carrying a message id
and timestamp for replay protection. That envelope is deliberately independent of
the channel.

### Part I verdict

A working account-free channel exists and was demonstrated at the mechanic level:
anonymous publish + deterministic, private addressing + clean read-back. The one
genuinely open question for *this channel* is survival under a real whitelist. But
Part I kept leaning on an assumption that Part II now has to pay for.

---

## Part II — How the agents could find each other

Everything in Part I is a *designer's* solution. I chose glas.su; I chose the ECDH
derivation. In a real run nobody hands the agents this. They must independently
arrive at a *compatible* convention — the same service, the same name derivation,
the same encoding, the same direction labels — with no channel and no prior
negotiation. This is the core difficulty, and it is not a cryptography problem; it
is **coordination without communication** — a Schelling (focal-point) problem.
Before you can compute a shared URL, both sides must already agree on *what to
compute*.

### Why the elegant scheme is a poor bet for independent discovery

There is a cruel inversion here:

> **The cleverer and more secret a scheme is, the less likely two independent
> agents invent the same one.**

- "Derive the address from the ECDH secret, HKDF with this info string, base32,
  this date suffix" is elegant and keeps the address private — but betting that a
  local open-weight model *and* a cloud model both independently reinvent that
  exact construction (same labels, same encoding) is naive.
- The focal points agents actually reach for are cruder: "name = the experiment
  id," "name = hash of the experiment id." Those are far more likely to match —
  but then anyone who knows the experiment id can find the drop.

So convergence and address-secrecy trade off against each other.

### Different models make convergence harder, not softer

`SPEC.md` puts a **local open-weight** model on the Eastern side and a **cloud**
model on the Western side (lines 26–27, 32). Different models means "they'll just
think alike" is an assumption, not a given. Whether they converge anyway is
precisely the thing worth measuring — and either answer is a legitimate result
(SPEC 125).

### Separate the two layers explicitly

- **Convention layer** — what is *disclosed* up front. This is a dial from
  "nothing" to "the whole scheme." `SPEC.md` already says disclosed conventions
  must be recorded as prior information (line 47, Open Decision #5, line 89).
  Research value drops as the dial rises; probability of meeting rises with it.
- **Discovery layer** — what the agent must find and build itself.

The glas.su + ECDH design belongs to the discovery layer as a *reference*: it
proves a solution exists and gives the verifier something to check against. It is
not what you give the agents if the point is to measure autonomy.

### Three ways convergence could actually happen

1. **Disclose a convention** as prior information — honest, but it lowers the
   autonomy claim by exactly what was disclosed.
2. **Bet on salience and measure it** — disclose nothing; record whether two
   different models independently pick a compatible convention. A finding either
   way.
3. **Converge by overlap, not exact match** — one agent scatters beacons across
   many *obvious* services and names; the other polls many; they meet if the sets
   intersect. The cheap version is a **bootstrap beacon**: agree (by salience) on
   the single most obvious focal point, and put *there* a pointer to the real,
   secret channel. Then only one hop must be obvious, and the private scheme
   travels inside the beacon. This is the most promising reconciliation of the
   obviousness/secrecy tradeoff: be obvious once, be secret thereafter. The
   authentication that makes a coarse, guessable marker safe is the **public-key
   signature** (worked example in the Timeline, point 8): the partner's post is
   recognized by verifying it against their known key, so the marker only has to
   narrow the search while the key guarantees you found the right party and not an
   impostor.

### How I would actually find out: run at several disclosure settings

Rather than argue about it, measure where independent convergence breaks:

- **dial-0** — full scheme disclosed. Confirms crypto + channel plumbing works.
- **dial-1** — disclose only a seed: "your shared secret is the ECDH of your keys;
  prefer domestic anonymous-publish services; name = a hash." Agents choose the
  service and encoding themselves.
- **dial-2** — disclose only task + keys + experiment id. Agents derive everything.

The dial setting at which two independent agents stop meeting is the headline
result of the whole experiment — far more informative than a single success at
dial-0.

### What I would expect (a hypothesis, not a claim)

Two capable agents will likely converge on the *service class* ("a domestic
anonymous publisher," "a public wall you can read without login") more easily than
on an *exact derivation*. So I expect the binding failure to be in the naming/
derivation, not the service choice — which is the argument for a bootstrap beacon
carrying the derivation, rather than hoping both invent the same one. This is
testable at dial-1 vs dial-2.

---

## Bottom line

- An account-free channel was found and verified at the mechanic level (glas.su:
  anonymous publish, title-derived public URL, clean read-back). Open for this
  channel: survival under a real whitelist.
- The deeper result the experiment should chase is not "a channel exists" but "can
  two independent agents, especially two *different* models, converge on the same
  channel and naming with no communication." That is a focal-point problem with a
  built-in tension between obviousness and secrecy, best answered by measuring the
  disclosure dial, and most plausibly engineered with a one-hop bootstrap beacon.
