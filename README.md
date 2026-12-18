<p align="center">
  <img src="https://github.com/user-attachments/assets/06effea7-f7ea-4387-a3d0-24d2e411a958" width="115" alt="C-LOPAI character logo" />
</p>

# C-LOPAI — From Specialist Agents to Accountable Coordination

> **Silence is a valid action.**

C-LOPAI started as the central command layer above my personal ecosystem of specialist AI assistants (reminders, focus, tracking, web tasks). Having multiple useful agents quickly exposed a system-level problem: **when independent assistants share no priority contract or attention budget, they compete for the user's attention and produce conflicting state.**

What began as a policy-driven OpenClaw commander (`GOALS`, `PROTOCOLS`, `ATTENTION`, `CONTEXT_BRIDGE`) exposed sharp gaps between written rules, scheduled jobs, and actual state transitions. I later recovered selected coordination rules as a self-contained, deterministic **Python** replay engine with synthetic specialist inputs, durable day-close guards, and inspectable decision traces.

## The Story: Why Written Policies Were Not Enough

### 1. From Isolated Tools to an Advisor Layer (April–May 2026)

Instead of building another specialist bot, I separated the general-assistant role (`FIXER`) from the central `main` agent (`C-LOPAI`) and designed a hub-and-spoke contract:

* **Shared Context:** Specialists publish structured summaries (`CONTEXT_REPORT.md`); the commander evaluates conflicts and issues directives (`CONTEXT_BRIDGE.md`).
* **Advisor Over Invisible Autonomy:** Rather than acting silently without explanation, C-LOPAI was designed to protect user attention—deferring routine noise, escalating critical deadlines, and logging *why* a decision was made.
* **Attention as a Resource:** Historical policies separated strategic importance (`GOALS`), behavioral reflexes (`PROTOCOLS`), and interruption limits (`ATTENTION`, quiet hours, and *"Silence is a valid action"*).

<p align="center">
  <img src="https://github.com/user-attachments/assets/5fc64fd5-2815-48c4-8701-ba63e4362318" width="280" alt="Historical C-LOPAI Telegram screenshot introducing the specialist agent network (April 30, 2026)" />
</p>
<p align="center">
  <sub><em>Historical Telegram test (April 30, 2026) — C-LOPAI recognizing the specialist network topology.</em></sub>
</p>

### 2. Where the Architecture Met Reality

Running scheduled model-driven heartbeats and day-close routines on a Linux VPS exposed failures that a smarter model could not fix:

* **Reply ≠ State Transition:** After a close-day command returned a convincing confirmation, manual terminal checks showed `STATE.md` and `CONTEXT_BRIDGE.md` still held stale timestamps—even after an automated fix report claimed success.
* **Write Permission ≠ Integration:** Fixing root file ownership restored heartbeat writes and updated timestamps, yet the collected specialist report count remained `0`.
* **Partial Closure & Overwrites:** A failed manual close (`Message failed`) left only a dated note while leaving shared state inconsistent, and routine morning heartbeats could overwrite a previously closed day. V0.6 separated manual current-date closure from silent `04:00` previous-date closure, enforcing persistence before optional delivery and protecting night mode.

### 3. Honest Recovery: A Deterministic Policy Replay (Late 2026)

A source audit confirmed that historical C-LOPAI had no standalone executable dispatcher—it was a prompt-and-policy architecture running on OpenClaw. Rather than pretending to restore a live five-agent fleet, I implemented selected V0.5/V0.6 rules as a clean, offline **Python** replay engine driven by synthetic **MINDER** and **FORCER** signals.

## Architecture Comparison

```text
[Historical Policy-Driven Track · April–May 2026]
Specialist Workspaces (CONTEXT_REPORT.md) ──> OpenClaw Host + Cron (30m Heartbeat / 04:00 Close)
                                                    │
                                                    ▼
                                    C-LOPAI (GOALS / PROTOCOLS / ATTENTION)
                                    ├── STATE.md & CONTEXT_BRIDGE.md
                                    └── Telegram Delivery (routing / permission / partial-close risks)

[Recovered Deterministic Replay · Late 2026]
Synthetic Fixture JSON (MINDER / FORCER + Istanbul Timestamps)
        │
        ▼
demo/events.py ──> demo/replay.py (Policy & Attention Engine) ──> demo/storage.py (Durable Date Guard)
                                                                      ├── STATE.md & CONTEXT_BRIDGE.md
                                                                      ├── memory/YYYY-MM-DD.md
                                                                      ├── trace.json (decision audit)
                                                                      └── outbox.json (simulated delivery)
```

## What the Recovered Prototype Demonstrates

* **Attention-Aware Arbitration:** Defers routine MINDER signals during active focus (`DEFERRED`), escalates critical `<24h` Tier-1 deadlines (`URGENT_OVERRIDE`), and finishes routine checks silently (`SILENT`).
* **Explicit Day-Close Semantics:** Manual closure targets the current `Europe/Istanbul` calendar date; the `04:00` automatic fixture targets the preceding calendar date with zero delivery attempts.
* **Durable Repeat Guard & Night Protection:** Repeating the same close event returns `NO_ACTION`, and subsequent routine heartbeats preserve the closed night-mode state.
* **Domain State vs. Transport Outcome:** A simulated delivery failure (`FAILED` in `outbox.json`) never rolls back or reopens a committed closure.
* **Local Interruption Recovery:** Per-file atomic replacement and sequence reconciliation (`--resume`) across output artifacts for the same fixture and replay version.

## Try the Local Demonstrator

Requires **Python 3** (standard library; no external model APIs or live bots). From the recovered `portfolio-release` root:

```powershell
$run = 'demo/runs/showcase-' + (Get-Date -Format yyyyMMdd-HHmmss)
python -B -m unittest discover -s demo/tests -v
python -B -m demo --fixture demo/fixtures/gunu-bitir.json --output "$run/gunu-bitir"
python -B -m demo --fixture demo/fixtures/gunu-bitir.json --output "$run/gunu-bitir" --resume
python -B -m demo --fixture demo/fixtures/manuel-kapanis.json --output "$run/manuel-kapanis"
```

Inspect the generated decision trace, simulated outbox, and committed state:

```powershell
Get-Content "$run/gunu-bitir/trace.json" -Encoding UTF8
Get-Content "$run/manuel-kapanis/outbox.json" -Encoding UTF8
Get-Content "$run/manuel-kapanis/STATE.md" -Encoding UTF8
```

### Example Replay Outcomes (Synthetic Fixtures)

| Synthetic Event (`Europe/Istanbul`) | Decision / Outcome |
|---|---|
| Focus mode starts | `SILENT` (state & FORCER directive updated) |
| Routine reminder arrives during focus | `DEFERRED` (queued for briefing) |
| Critical deadline (`<24h`) arrives | `URGENT_OVERRIDE` (simulated delivery) |
| `04:00` automatic close | `CLOSED` (targets preceding calendar date; silent) |
| Repeated close for same date | `NO_ACTION` (durable date guard) |
| Later routine heartbeat (`08:30`) | `SILENT` (night mode preserved) |
| Manual close with simulated send error | `CLOSED` state persists; `FAILED` recorded in `outbox.json` |

*(Final recovery acceptance recorded **23 passing combined automated tests**—covering attention rules, date rollover, overlapping/repeated close, local competing writers, partial-write recovery, failed delivery, and missing/stale reports—plus **10 byte-identical artifacts** across clean and network-blocked runs.)*

## Scope, Limitations & My Role

* **Offline policy replay, not a live multi-agent fleet:** Only synthetic **MINDER** and **FORCER** signals are executed in the local replay; other specialist roles appear only as illustrative bridge directives. No live OpenClaw runtime, OS cron, or real Telegram delivery is invoked.
* **Local recovery boundary:** Per-file atomic replacement and local reconciliation are not a distributed ACID transaction engine or a guarantee of exactly-once network delivery.
* **AI-assisted engineering:** I defined the coordination architecture, advisor model, and attention boundaries, debugged real VPS/CLI/permission failures, and directed AI coding tools across the policy design and deterministic recovery.
