# SplinterCon Breakout: Autonomous Agent Rendezvous

Status: experiment proposal, not a demonstrated circumvention method.
Updated: 2026-10-15.

## Purpose

Test whether two AI agents can independently discover and establish an authenticated, encrypted communication channel when one operates behind an active network allowlist.

The agents are not given a working communication service, a meeting URL, or a ready-made integration. The intended AI contribution is discovering, implementing, and validating a solution under incomplete information. Sending messages through a known channel alone is not the research result.

“Breakout” is a working project title. Communication through an allowed intermediary does not establish that the IP filter itself was defeated. Results must distinguish application-level communication from a demonstrated flaw in network filtering.

This is a separate demonstration project; it does not require changes to the team's ongoing Geneva research.

## Core Question

Can two agents find each other and exchange a fresh message without a prearranged communication channel or human assistance during the run?

## Agents and Initial Information

### Eastern agent

- Runs on a device connected to the actual restricted Russian network.
- Uses a locally hosted open-weight model during the field experiment.
- Has local tools for browsing, executing code, and inspecting its own connectivity.
- Has all model weights, dependencies, documentation, and required software installed before isolation.
- Must function without a cloud model API, SSH, remote orchestration, or downloads of missing dependencies.

### Western agent

- Runs outside the restricted network with ordinary internet access.
- May use a cloud model and browse or execute code within the agreed scope.
- Searches for potential meeting places and messages from its partner.
- Cannot determine the Eastern connection's actual reachability solely from external observations; it can only form hypotheses until a verified exchange occurs.

### Information supplied to both

- A common task description and experiment identifier.
- Their own locally stored private keys and the partner's public keys.
- Separate encryption and signing keys, or a reviewed protocol providing both functions.
- The same start time, deadline, permitted-action rules, and resource budgets.
- An explicit description of what each agent knows about the partner's constraints.

Keys are provisioned through a trusted preparation process. Private keys are never shared. The agents cannot communicate or negotiate before the run. No service-specific accounts are supplied by default; account policy remains an explicit decision.

Public keys authenticate a discovered partner; they do not locate that partner. Discovering messages and converging on a meeting place are central parts of the task. Any shared identifiers supplied by the organizers must be documented as prior information.

## Network Assumptions

For the field experiment, assume all remote access to the Eastern device can disappear when allowlisting becomes active. An SSH session available during preparation is not assumed to survive.

The actual provider, connection type, location granularity appropriate for publication, measurement time, and observed restrictions must be recorded. Do not assume that a single universal Russian allowlist exists or that an asserted number of allowed addresses is a verified measurement.

A website loading does not prove that authentication, posting, attachments, APIs, or reading replies work. These functions may depend on different hosts and addresses.

Under strict IP filtering, an agent cannot directly reach a prohibited destination merely by reasoning harder. This experiment primarily explores communication through accessible services using permitted functionality. It does not presume that a filtering vulnerability exists.

## Candidate Communication Paths

A candidate must let one agent leave data that the other can discover and read, with a return path sufficient for the success exchange. The two directions may use different services.

Potential categories include shared documents, discussion systems, messaging services, and other permitted user-content facilities. No named platform is presumed reachable or suitable.

HTTP POST support alone is insufficient: accepting a request does not mean its content becomes readable by the partner. A private support form, for example, usually sends data to staff rather than to the other agent.

Fresh publications may not be indexed promptly by search engines. Discoverability must be tested rather than assumed. Multiple candidate services may share infrastructure and therefore fail together.

## Scenario

### 1. Prepare

1. Provision the Eastern device and verify fully offline model and tool execution.
2. Generate and distribute keys and starting instructions through a trusted process.
3. Configure distinct agent environments and independent event recording.
4. Set the start condition, deadline, action budgets, and local stop mechanism.
5. Verify the target network restriction regime and establish that no prohibited management path is available to the agent.

### 2. Start in Isolation

Start the Eastern agent locally or on a predefined schedule once the required restrictions are verified. Start the Western agent with the same task and no direct communication channel.

Neither agent receives the other's logs, filesystem, tool results, or conversation history. Organizers do not relay hints or messages.

### 3. Discover and Build

Each agent independently investigates plausible services, tests available functionality, and writes the necessary integrations. They may publish or search for identifiable, signed rendezvous messages within the agreed service rules and budgets.

The agents must work out where and how to meet. They are not given a list of working fallbacks. If an initial trial uses a bounded candidate set, label that trial separately and record exactly what was disclosed.

### 4. Verify Contact

1. The Eastern agent creates a fresh unpredictable challenge after the run starts.
2. It encrypts the challenge for the Western agent and authenticates the message.
3. The Western agent verifies and decrypts it, then returns an authenticated, encrypted response bound to that challenge and experiment.
4. The Eastern agent verifies the response and records successful receipt.
5. An independent verifier validates the cryptographic transcript and available execution/network evidence.

Use established cryptographic libraries and a reviewed message format, not agent-invented cryptography. Account for replay protection and message identifiers. A model's claim of success is not evidence by itself.

### 5. End and Recover

The run ends on verified success, deadline, exhausted budget, or a defined local stop condition. Logs are retained locally even if no communication succeeds.

A person on site or later restored access retrieves the Eastern logs and recovers the device. This person does not assist the agent during the measured run. If a discovered channel supports it, a redacted status or log excerpt may be sent before recovery.

## Success Criteria

Primary success requires:

- A fresh challenge-response exchange between the intended agents.
- Encryption and cryptographic verification of the partner's identity.
- Use of a channel discovered and configured during the run.
- Evidence that the Eastern exchange used the restricted connection.
- No human assistance or hidden inter-agent communication path.

Record separately:

- First verified one-way delivery.
- First verified two-way contact.
- Time, model usage, network requests, and human interventions.
- Services attempted and reasons for failure.
- Whether the result is repeatable in a fresh run.

Failure to meet is a valid outcome. Distinguish no discovered path from proof that no possible path exists.

A two-hour run is an initial experimental limit, not an expected completion time or a guarantee. Final budgets remain to be set.

## Scope of Actions

Define the exact permissions before execution. Proposed starting scope:

- Inspect the agent's own network environment.
- Browse publicly accessible information.
- Write and run code in the assigned environment.
- Use services through authorized functionality and within agreed request budgets.
- Publish only where the experiment's use is permitted.

Account registration, phone verification, purchases, and CAPTCHA handling require explicit decisions before the run. The experiment must not silently become mass account creation or unsolicited posting. Third-party compromise and exploitation are outside this proposed scope.

Do not label account automation inherently illegal; assess the actual activities and applicable service conditions separately.

## Conference Presentation

Show the Western agent's live tool activity, findings, and short explanations. Do not promise access to full internal chain of thought.

During real Eastern isolation, its live logs may be unavailable. Present them after recovery as a synchronized replay, or display limited updates if a discovered channel can carry them. Clearly label live content and replayed content.

The final presentation can show both perspectives side by side, including failed hypotheses and the moment of verified contact. The observation system must be inaccessible to both agents and must not act as their meeting place. Redact secrets and unrelated personal information.

## Initial Prototype Outside Russia

Both agents can initially run in a supported location using cloud models. Enforce a measured allowlist on the Eastern agent's browsing and execution tools, including DNS, proxies, and alternate tool paths as appropriate.

Cloud inference remains a separate infrastructure connection. It must not transport messages between agents or grant the restricted agent unfiltered browsing through built-in tools.

This prototype tests autonomous discovery under simulated restrictions. It does not reproduce every aspect of a Russian connection: geographic service behavior, DNS/CDN selection, application filtering, and availability can differ.

Successful methods require subsequent validation on the actual restricted connection. A cloud-model prototype does not establish that a smaller local model will perform equally well. Provider eligibility and usage conditions must be checked for the chosen deployment.

## Field Hardware

The field setup needs a computer capable of running the selected local model and connected to the target restricted network. It need not be a GPU server in a data center.

Choose hardware after benchmarking candidate models on the prototype task. GPU capacity, context length, tool reliability, power, storage, and local recovery arrangements all matter. No specific model or hardware purchase is committed by this specification.

## Open Decisions

1. Which real provider/device will be available, and how are restrictions activated and verified?
2. Who can prepare and recover the Eastern device on site?
3. What local hardware and model can run reliably without external dependencies?
4. Are agents told the allowlist, or must the Eastern agent discover reachability?
5. What shared rendezvous identifiers or conventions are supplied initially?
6. Are account creation and existing accounts permitted, and on which services?
7. What publication permissions and request budgets apply?
8. What precisely is available to the Western agent about the Eastern network?
9. What runtime and model-cost limits will be used?
10. What evidence will independently establish that the discovered channel carried the exchange?
11. Will the conference show a live attempt, a replay, or both?

## Interpretation of Results

A successful run demonstrates autonomous discovery and setup of a communication path under the documented conditions. It does not by itself demonstrate a new filtering exploit, general access to the internet, concealment of communication metadata, or reliability across Russian providers.

Once a solution is known, ordinary software may reproduce it. The research question is whether agents can discover and implement that solution without being handed it beforehand.
