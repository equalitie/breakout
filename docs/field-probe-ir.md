# Field probe — Iran vantage (first measurement)

Project: SplinterCon Breakout (see `SPEC.md`).
Status: first reachability measurement from a real Iran-based host.
Date: 2026-11-21.
Companion: `pi-field-setup.md`, `allowlist-model.md`, `rendezvous-candidates.md`.

**Opsec:** the host IP, credentials, and operator are NOT recorded here (group
request: the IR machine IP must not be visible to anyone outside the group or to
conference participants). Refer to it as **IR-VPS**.

## Host

- Ubuntu 26.04 LTS, x86_64, 2 vCPU, ~1.9 GB RAM. A small datacenter VPS — **no
  GPU, too little RAM for a useful local model.** Confirms the `pi-field-setup.md`
  split: the model brain stays on our own box outside; IR-VPS is the tool/egress
  executor.
- Access: **only via a jump server** (direct connection to the box is not
  permitted). Nested SSH: jump → box (non-standard port). Per operator request, a
  non-root sudo user `user` was created and all further work runs as `user`, not
  root. Jump/box IPs and credentials are kept out of the repo.

## What this connection actually is

A **datacenter / wired Iranian connection with the national blocklist**, NOT the
mobile "whitelist shutdown" regime. This is the crux distinction from
`pi-field-setup.md`: allowlists bite on **mobile** networks; a wired datacenter
link shows the softer blocklist mode.

### Reachability (one GET each, read-only; not a scan)

| Target | Result | Reading |
|---|---|---|
| google.com, github.com, cloudflare.com, api.anthropic.com | **reachable** (200/301/404) | general foreign internet is open here |
| telegram.org, x.com | **silent timeout ~8 s** | classic Iran DPI drop by SNI (nationally blocked) |
| aparat.com, digikala.com, divar.ir, rubika.ir, shaparak.ir | **reachable** | domestic services up |
| varzesh3.com, telewebion.com, virgool.io | **fast fail ~0.13 s** | reset/no-route — recheck; `virgool.io` was a rendezvous candidate |

Two distinct failure signatures seen: **slow silent timeout** (telegram, x.com =
DPI null-route of blocked foreign SNIs) vs **fast 000** on some domestic names.

### Recheck of the fast-fail names (2026-11-21, layered)

virgool.io, varzesh3.com, telewebion.com all fail at the **DNS layer**: the box's
resolver (systemd-resolved → upstream) returns **NXDOMAIN**, while a control
(digikala.com) resolves fine. So the fast 000 was **DNS-level blocking**, a
*second* filtering layer distinct from the SNI/DPI timeout. varzesh3 is a major,
legitimate Iranian site, so NXDOMAIN there means the upstream resolver is filtering
(provider-specific or national), not that the site is down.

Consequences: **drop `virgool.io` as a rendezvous candidate on this connection** —
it does not resolve here, and relying on an alternate DNS is fragile and
circumvention-adjacent. Record DNS NXDOMAIN as an active filtering layer here.

## Real anonymous-publish service found + test post (2026-11-21)

**`pasted.ir`** — an Iranian (.ir) pastebin, the domestic analog of glas.su. From
the IR box, confirmed **end to end**:

- Reachable only with a **browser User-Agent** (python/urllib UA gets an instant
  `RemoteDisconnected` — a UA/TLS-fingerprint filter at the edge; curl+browser UA →
  200 over HTTP/2, TLS1.3, valid cert).
- **Anonymous no-account write:** `POST /create/` (multipart) needs a `csrftoken`
  cookie from a prior `GET /create/` + header `X-CSRFToken`, fields `content` and
  `language` (numeric id; required — missing it 500s), optional `expiration`.
  Returns JSON `{"id":"<rand6>","url":"https://pasted.ir/<rand6>/"}`.
- **Public read-back:** clean GET of `pasted.ir/<id>/` → HTTP 200 with the content
  visible, no cookies/auth. Verified with a unique marker on a throwaway 1h paste.

**Discovery gap (blocks rendezvous as-is):** the paste id is a **server-assigned
random short id** — NOT title-derived, no custom-slug/alias feature (the "alias"
in the client JS is only language aliases), and no public recent/listing/search
(`/recent`, `/explore`, … all 301 to the SPA). So a partner can neither *compute*
nor *enumerate* Eva's URL. pasted.ir gives a perfect anonymous write+read primitive
but **no deterministic or guessable locator** — exactly the discoverability problem
SPEC flags (POST support alone is insufficient without a return/discovery path).

Open options: (a) keep hunting for a domestic service with a title-derived or
**custom** URL; (b) a bootstrap beacon on a discoverable focal point that carries
the random id; (c) accept out-of-band id sharing (weakens the no-prearranged-channel
claim). Unresolved — the next real design decision.

## Consequences for the experiment

1. **We have a real Iranian vantage with real filtering, but in blocklist mode,
   not allowlist/shutdown mode.** Honest framing: this proves reachability under
   Iran's standing censorship, not survival under a hard mobile shutdown. Record
   results as "IR datacenter, blocklist regime, 2026-11", a labeled profile
   (SPEC line 89), never as "the Iranian allowlist".
2. Because foreign internet is open here, the box can also reach our own
   infrastructure and cloud model APIs directly — so for a faithful test we must
   still **enforce the restriction in software** (the `allowlist-model.md` regime),
   or wait for / obtain a mobile link that is actually under the allowlist
   (`pi-field-setup.md`: Android + SIM, USB-tethered). The datacenter link alone
   does not reproduce the shutdown.
3. `api.anthropic.com` is reachable → Adam-style cloud inference works from here,
   but per SPEC the Eastern brain must not depend on a cloud API that a real
   shutdown would block; keep inference on our own box.

## Next (proposed, not yet done)

- Recheck the fast-fail domestic names (varzesh3 / telewebion / virgool) — block
  vs transient; decide if `virgool.io` stays a rendezvous candidate.
- Probe whether a *mobile* Iranian link (the real allowlist) is obtainable, since
  the datacenter link is blocklist-mode only.
- Stand up a minimal, non-root tool-runner on IR-VPS so the agent's egress can be
  driven from our outside brain (no fixed tunnel; operator rule #2).
