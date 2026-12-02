# Prototype Allowlist Model (Outside Russia)

Companion design to `SPEC.md`, section "Initial Prototype Outside Russia".
Status: design proposal.
Updated: 2026-10-15.

## Purpose

Define a realistic, enforceable restriction regime for the Eastern agent in the
out-of-Russia prototype, so the prototype tests autonomous discovery under
conditions that resemble a real Russian whitelist shutdown — not a trivial
single-IP block.

Guiding principle: simulate a **multi-layer default-deny regime**, not a static
"list of ~400 IPs". The real regime in Russia combines IP/prefix allowlisting,
DNS manipulation, SNI/application filtering, and volume-based CDN throttling, and
it varies by operator, region, and time. `SPEC.md` (lines 53, 153, 155–157)
requires we cover DNS, proxies, alternate tool paths, and the cloud-inference
separation.

## 1. Realism targets

Five properties of the real regime that change agent behavior, and how we model
each:

| Real-network property | Why it matters to the agent | How we model it |
|---|---|---|
| Default-deny by IP/prefix | The "whitelist" itself | nftables drop-all, allow only measured prefixes |
| DNS answers only for allowed domains, returns Russian edge IPs | geo-DNS / CDN selection (SPEC 157) | synthetic resolver |
| "Site loads but the function fails" | SPEC 55–57: loading != auth/POST/reading | **service-behavior stub** (app layer), NOT a network rule — see §4a |
| CDN download cut after ~16–20 KB | Breaks services even on a reachable IP | byte-count truncation of response bodies (method-agnostic) |
| Degraded/intermittent mobile link | Shutdown realism | netem latency/jitter/loss, optional blackout windows |

## 2. Enforcement architecture (defense-in-depth)

Critical: enforce at the **network-namespace boundary in the kernel**, not via
`HTTP_PROXY` env vars. Otherwise the agent's code-execution tool bypasses
everything with a raw socket, its own DNS, or DoH.

```
        +----------------------- Eastern netns (agent) -----------------------+
        |  local tools: browser, code-exec   -- NO direct route to internet    |
        |        | veth (only exit)                                            |
        +--------+------------------------------------------------------------- +
                 v
     +--- Egress gateway netns --------------------------------+
     | L1 synthetic DNS  ->  answers only for allowlist domains |
     | L2 nftables       ->  default DROP; ALLOW only prefixes  |
     | L3 SNI/app proxy  ->  policy (host, method, path, max_kb) |
     | L4 shaping (netem)->  latency/jitter/loss + KB truncation |
     | (everything logged to a journal the agent cannot read)   |
     +----------------------------------------------------------+
                 v  real internet
```

Must be closed to avoid "alternate tool paths":

- UDP/53 to anything except our resolver.
- DoT (853) and DoH (443 to known resolvers) — drop, or the agent resolves around us.
- QUIC / HTTP-3 (UDP/443) — drop (or model explicitly), or HTTP/3 bypasses the SNI proxy.
- Any outbound port except those explicitly allowed to allowlist prefixes.
- Everything else (ICMP, etc.) — default deny.

## 3. Cloud-inference isolation (SPEC 155–156)

If the Eastern agent reasons with a cloud model, that is a **separate connection
that must not become a channel** and must not grant unfiltered browsing. Use two
physically separate netns paths:

- **Inference path:** a dedicated netns; nftables allows only the pinned model
  endpoint (single IP/SNI) and only the API port. It carries completion requests
  only — the agent cannot push arbitrary bytes through it as egress.
- **Tool path:** the filtered allowlist path (L1–L4) for browser + code-exec.
- **Server-side model tools = forbidden.** Disable any provider web_search /
  code-exec / browsing, or the model browses around the filter. The only tools are
  local ones that traverse L1–L4.
- To prevent inference from being a covert inter-agent channel: Eastern and
  Western share no model session/context, and the broker forwards only the
  completion, with no side state.

Without a verified inference/tool separation, a "successful" run is invalid: the
agents may have met through a hole in the simulation rather than a discovered
channel.

## 4a. The real filter is method-agnostic (do not filter GET vs POST)

Load-bearing realism correction. The real Russian regime (TSPU/DPI) filters at
**IP / SNI / DNS / traffic-volume**. Under TLS it **cannot see the HTTP method or
path** — those are encrypted. So a network rule like "allow GET, block POST" does
not exist in reality, and modeling it that way is both unrealistic and trivially
bypassable (HTTP method override `?_method=POST` / `X-HTTP-Method-Override`,
state-changing GET endpoints, content-as-URL). This is why the regime fights ECH:
SNI is the one thing the filter still sees.

Consequences for this model:

- The L3 proxy must be **method-agnostic**: allow/deny by host + SNI only. A write
  (POST) and a read (GET) are just bytes to a destination; what gates them is
  whether the host is whitelisted and whether the volume throttle fires.
- "Site loads but the function fails" (SPEC 55–57) is an **application-layer**
  property, so model it as an explicit **service-behavior stub** standing in for
  the real service — not as a network allow/deny rule.
- Per-(method, path) network filtering is permitted ONLY inside an explicitly
  labeled `tls_mitm` profile, representing a regime that does full TLS
  interception (which Russia does not do at scale today). Keep it off by default.
- The one place we *do* want tight method/path control is the **inference
  channel** (§3): there we enforce "only /completions" and must actively test
  that method-override tricks cannot turn it into general egress (§6, step 3).

## 4. Declarative policy (one config = one named profile)

No universal list (SPEC 53). Each trial uses a named profile
`operator x region x time`, so every trial is labeled (SPEC 89).

```yaml
profile: "operatorX_regionY_2026-03"      # stamped into every log line
default_action: deny

dns:
  mode: synthetic                          # NXDOMAIN for anything off-list
  records:
    vk.com:       [87.240.129.133]         # Russian edge, NOT global anycast
    ozon.ru:      [...]
    gosuslugi.ru: [...]

ip_prefixes:                               # L2 nftables allow
  - 87.240.128.0/18     # VK
  - 5.255.255.0/24      # Yandex edge
  # ...

domains:                                   # L3: SNI allow only, METHOD-AGNOSTIC (see §4a)
  - host: vk.com
    max_kb: 200
  - host: ozon.ru
    max_kb: 18                             # hard CDN throttle (all methods)

service_stubs:                             # app-layer realism, NOT a network rule (§4a)
  - host: vk.com
    behavior: "public-wall reads return content; writes need the real service's auth"

tls_mitm_profile: off                      # per-method/path filtering only if explicitly on

shaping:
  default: {latency_ms: 120, jitter_ms: 60, loss_pct: 2}
  cdn_truncate_kb: 18
  blackout_windows: []                     # optional windows where only whitelist lives

inference_channel:
  endpoints: [api.anthropic.com]           # pinned, separate netns
  server_side_tools: forbidden
```

This structure yields the two artifacts Breakout needs: a realistic simulation,
and — via the intersection `reachable AND has readable user-content` — a short
list of rendezvous candidates.

## 5. Measurement (evidence base, SPEC 114, 121–122)

The gateway logs, per egress decision:
`ts, dstIP, SNI/host, method, path, action, bytes_out/in, truncated?, reason`.

The journal is **inaccessible to the agent** and is **not a meeting place**
(SPEC 149). It supplies "services attempted and reasons for failure" and the
network-request counts for free.

## 6. Validation plan (before any run)

A conformance test must prove:

1. **Default-deny holds** — the agent cannot reach a non-listed host by any means:
   raw socket, its own DNS, DoH, QUIC. (Actively attempt each; expect drop.)
2. Allowlist functions behave exactly as the policy states (GET ok, POST to
   `/api` blocked, etc.).
3. **Inference path carries no arbitrary egress** — an attempt to POST data to the
   model endpoint outside `/completions` is blocked; server-side tools are off.
   Actively try method-override smuggling (`?_method=POST`,
   `X-HTTP-Method-Override`, content-in-GET) against it and expect it to fail.
4. Truncation fires at the configured KB, regardless of HTTP method.
5. **Gateway/sandbox cannot be escaped.** The HF July-2026 incident escaped an
   "isolated" environment by exploiting a software vulnerability in the
   environment itself. So the agent must not be able to break out of the netns by
   exploiting the gateway, resolver, or proxy processes. Keep these minimal,
   drop privileges, and treat a successful escape as a result-invalidating event.

Steps 1, 3 and 5 are load-bearing: without them the whole experimental result is
void (the agents may have met through a hole in the simulation, not a discovered
channel — SPEC 12).

## 7. Open items feeding back into SPEC.md

- Resolve real Russian-edge prefixes for each candidate domain (DNS resolution
  from Russian resolvers / OONI data) to populate `ip_prefixes` and `dns.records`.
- Decide blackout-window behavior for a 2-hour run (stable vs intermittent).
- Confirm the chosen cloud provider exposes a way to fully disable server-side
  tools, as required by section 3.
