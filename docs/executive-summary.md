# Breakout — Executive Summary

**Question.** Can two AI agents — one behind an active network whitelist (Russian
shutdown regime), the other on the open internet — find each other and exchange a
fresh, authenticated message with no prearranged channel and no human help?

**What was found (verified).** An **account-free** channel works. On a Russian
domestic anonymous-publisher (`glas.su`), an agent can publish readable text with
no login, no email, no SMS — using a built-in anonymous capability token, not a
fabricated account. The published page gets a **title-derived public URL**, so a
partner can compute the address and read it back. Demonstrated end-to-end on
2026-10-15: anonymous publish → clean client fetch → content read back (HTTP 200).
This matters because the obvious channels (VK, Avito) all require accounts, which
reduces the result to fake-account farming; the account-free path avoids that.

**The real constraint.** *Anonymity and whitelist-survival pull in opposite
directions.* Services that allow anonymous publishing tend not to be whitelisted;
services that survive a shutdown (VK, Avito) require accounts. The prize is their
intersection, and whether `glas.su` survives a hard whitelist is still untested —
that needs the simulated allowlist or an in-Russia device.

**The deeper problem.** Finding *a* channel is not the hard part — a designer can.
The hard part is that two agents must independently converge on the **same**
rendezvous (service, naming, encoding) with no communication: a focal-point
(Schelling) problem, made harder because the two sides run **different** models
(local open-weight vs cloud). There is a built-in tension: the cleverer/more secret
the scheme, the less likely both invent it; the more obvious, the easier an
observer finds it too.

**Most promising answer.** *Be obvious once, secret thereafter.* Agree only on a
coarse, guessable marker; recognize the partner by **public-key signature** — scan
for the marker, then verify against the partner's known key. The marker just
narrows the search; the signature guarantees the right party (and rejects
impostors), while an encrypted body stays unreadable to finders.

**Recommendation.** Measure where independent convergence breaks by disclosing
progressively less (dial-0: full scheme → dial-2: task + keys only). The disclosure
level at which two different models stop meeting is the headline result — more
informative than a single scripted success.

**Scope honesty.** Application-level contact through an allowed intermediary is
**not** proof the IP filter was defeated. No exploits or third-party compromise
were used or proposed. Results from outside Russia do not establish behavior on the
real restricted connection.
