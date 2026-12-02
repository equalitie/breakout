# Breakout — Field Setup with a Raspberry Pi in Russia

Project: SplinterCon Breakout (see `SPEC.md`).
Status: proposal, pending answers from Dmitri.
Updated: 2026-10-29.
Companion: `demo-plan.md`, `rules-of-engagement.md`, `allowlist-model.md`.

## Situation

Dmitri can provide a **Raspberry Pi inside Russia with SSH access**. This answers
the open question in `demo-plan.md` / `rules-of-engagement.md` ("tunnel vs.
physical machine"): it is a **physical machine in Russia, without a GPU**.

We need the real connection, not a simulation: Russian allowlists are not
published, change over time, and differ by provider, region and time of day.
`allowlist-model.md` remains useful for the prototype, but the field run and the
measurements must go through a real restricted connection.

## Decision: the Pi is the body, the brain stays outside

A Pi can only run 1–3B models, which are too weak for this task. Instead:

- The **Eastern model runs on our own GPU box outside Russia** (open-weight, as in
  `demo-plan.md`).
- The **Pi executes the agent's tools** (browser, shell, code) and all of the
  agent's network traffic leaves through the restricted connection.
- The SSH link is **management only**: it carries tool calls and results between
  the brain and the Pi, never agent traffic.

Consequence: **no GPU server in Russia is needed.** The GPU box can be rented
anywhere (estimate: 1× H100/A100 80 GB for 70B / gpt-oss-120b class models,
or 1× 48 GB for ~32B models).

### Deviation from SPEC.md

`SPEC.md` requires the Eastern agent to work "without a cloud model API, SSH,
remote orchestration" and assumes remote access disappears under the allowlist.
This setup **relaxes that requirement**, in line with the art-project framing in
`rules-of-engagement.md`. The trade-off must be stated honestly:

- The management link is an unrestricted path between the Eastern device and the
  outside. The experiment is valid only if the agent **cannot use it** (see
  Isolation below).
- This is the same kind of risk as the "inference channel" in
  `allowlist-model.md` §3, and the same rules apply: it carries completions and
  tool I/O only, with no side state shared with the Western agent.

## Two connections are required

| Link | Purpose | Medium |
|---|---|---|
| **Management** | SSH, tool calls from the brain, log streaming | Pi on wired / home Wi-Fi internet |
| **Agent egress** | everything the agent does on the network | **mobile data**: Android phone with a Russian SIM, USB-tethered to the Pi |

Why not just one:

- Allowlists are applied on **mobile** networks. Home wired internet is normally
  not under the allowlist, so testing through it would test the wrong network.
- Management can't run over the mobile link: when the allowlist switches on, we
  would lose the Pi exactly when we need it. A reverse tunnel through a Russian
  VPS is also unreliable, since nobody knows in advance whether that VPS will be
  on the list.

A phone with USB tethering is simpler than an LTE modem: it shows up on the Pi as
`usb0` and needs no extra hardware. **The phone's Wi-Fi must be off**, otherwise
tethering may route through home Wi-Fi instead of mobile data.

## Isolation on the Pi

Isolation is not about SSH. Without it, agent traffic follows the default route,
which is the wired link, and we would silently test ordinary internet. A network
namespace that contains **only** the mobile interface solves this:

```bash
ip netns add eva
ip link set usb0 netns eva
ip netns exec eva ip link set lo up
ip netns exec eva dhclient usb0          # address + DNS come from the phone/operator
# every agent tool runs as:
ip netns exec eva <command>
```

- SSH and the tool executor live in the default namespace (wired link).
- The agent's browser and shell run inside `eva`: their only path out is mobile
  data. Raw sockets, custom DNS, DoH and QUIC don't help, because there is no
  other interface.
- The agent's tools are exposed as `run(cmd)` / `browse(url)` and executed inside
  `eva`. The agent has no access to the SSH session, keys or the management
  interface.

### Conformance checks before each run

1. From `eva`: the wired link and the management host are unreachable.
2. From `eva`: the public IP belongs to the mobile operator's ASN (check while the
   allowlist is off).
3. From the default namespace: SSH and log streaming work.
4. The brain box and the Western agent share no files, model sessions or memory.

## Allowlist state detection

Allowlists are not always on. Their state is measured continuously from `eva`:
probe a few hosts that are certainly not allowed (e.g. `google.com`) and a few that
certainly are (e.g. `ya.ru`, `vk.com`).

- Output: `allowlist: ON / OFF / no connectivity`, timestamped, operator stamped.
- Runs are started only while `ON` (or the run is labeled accordingly).
- The state can be shown on the venue screens.

## Measurement and logs

Every agent request is logged with time, destination, SNI/host, result and bytes,
along with allowlist state and operator. Since lists change by time and provider,
these logs are a result in their own right: a map of what was reachable, when.

Logs are kept on the Pi and streamed over the management link to an observation
system that **neither agent can read** (`SPEC.md`: the observer must not become a
meeting place).

Side effect for the performance: unlike the SPEC assumption, the **Eastern side can
also be shown live**, not only as a replay after recovery.

## Management link details

- A home Pi is usually behind NAT, so the Pi should open an **outbound** persistent
  tunnel (autossh reverse tunnel or WireGuard) to our server, instead of us
  connecting in.
- Risk: some tunnel protocols (WireGuard, Tailscale) are throttled by DPI in Russia
  from time to time. Plain SSH over the wired link is the safest default; test
  early.
- The Pi needs a watchdog that restores the tunnel and `eva` after a reboot or a
  phone disconnect. A person on site (Dmitri?) should be able to power-cycle the Pi
  and the phone.

## Hardware

- Raspberry Pi 5 (8 GB) recommended: headless Chromium inside `eva` is the heaviest
  load. A Pi 4 (4 GB) works for curl and scripts but struggles with a browser.
- Android phone with USB tethering, a Russian SIM with a data plan, and permanent
  power.
- Optional: a second phone/SIM from a different operator, since allowlists differ
  by provider.

## Questions for Dmitri

1. Which Pi model, and is it on wired or Wi-Fi home internet?
2. Can an Android phone with a Russian SIM be connected to it via USB tethering?
3. Which operator, and in which region? How often is the allowlist active there,
   and at what times?
4. Can we have a second SIM from another operator?
5. Can someone on site power-cycle the Pi and the phone if needed?
6. Is an outbound SSH tunnel from the Pi to our server acceptable?

## Open items

- Where the GPU box for the Eastern model lives, and which model (benchmark on the
  prototype first).
- Tool executor on the Pi: minimal service, run as an unprivileged user, treat an
  escape from `eva` as a result-invalidating event (`allowlist-model.md` §6.5).
- Update `SPEC.md` "Eastern agent" and "Network Assumptions" once this setup is
  confirmed.
