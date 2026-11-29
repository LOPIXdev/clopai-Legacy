# C-LOPAI Komutan · L1 Karargâh Replay

This deterministic runner is new L1 code based on the preserved V0.5 [attention policy](../policies/ATTENTION.md), [protocols](../policies/PROTOCOLS.md) and the V0.6 [commander rules](../policies/AGENTS.md). It uses the historical [state](../contracts/STATE.md), [bridge](../contracts/CONTEXT_BRIDGE.md) and [report](../contracts/CONTEXT_REPORT.md) fields. MINDER supplies synthetic reports and FORCER consumes its bridge directive and renders a synthetic report. FIXER, SHAPER and HEALER appear in the directive map as reference roles.

## Run

From the release root, use Python 3.10+ with the standard library.

```powershell
python -B -m demo --fixture demo/fixtures/karargah.json --output demo/runs/karargah
python -B -m demo --fixture demo/fixtures/manuel-kapanis.json --output demo/runs/manuel-kapanis
python -B -m unittest discover -s demo/tests -v
```

Use a fresh output directory per run. The program rejects an existing directory. The two scenarios use synthetic events and an in-process delivery simulation. `delivery_ok: false` simulates a transport failure. The replay reads the fixture and writes to the specified Karargâh.

## Inspect a run

- `trace.json` gives the input event, protocol, attention decision and reason, write and delivery order, and diffs for commander state and bridge. A close result is `CLOSED` or `NO_ACTION`.
- `outbox.json` records only simulated delivery attempts and their outcomes. Silence, deferral and automatic day close leave no attempt.
- `STATE.md`, `CONTEXT_BRIDGE.md`, `specialists/` and `memory/YYYY-MM-DD.md` are generated Karargâh records. The historical files under `policies/` and `contracts/` remain the references.

## Policy decisions for this replay

| Input | Behavior |
| --- | --- |
| `user` | Turkish aliases start or end Odak and close the day. Odak expires after three hours. An active Deadline outranks a new Odak request. |
| `minder` | A one-line report has a Tier from 1 to 3 and can include a deadline with a UTC offset. A future Tier 1 deadline under 48 hours activates Deadline. An official Tier 1 deadline under 24 hours bypasses quiet hours, focus, spacing and the daily budget. This signal can reopen a closed day. |
| Attention | An ordinary Tier 1 Deadline interruption respects a five-successful-send daily budget and one-hour spacing. Quiet time is 23:00–07:30 per V0.5 ATTENTION.md. Routine reminders and suppressed alerts wait for the morning briefing. |
| `morning_briefing` | A queued briefing can be attempted once per local date at 08:00–09:00, outside Odak. A failed briefing leaves its queue intact. Briefings and requested close replies are outside the active alert budget. |
| `heartbeat` | Routine heartbeat stays silent and preserves a closed day and its night directives. |
| `auto_close` | The explicit schedule event models the 04:00 Istanbul rule and closes the prior date. Manual close uses the current local date. A target date closes once per replay and generates one daily note. State, bridge and note are written before any manual confirmation attempt. |

Fixture timestamps must include an offset and be in chronological order. The clock uses the staged policy's fixed Istanbul UTC+3 offset and takes all times from the fixture. Each invocation starts a fresh replay. The runner covers the focus, deadline, attention and close paths above. The broader protocol library and historical OpenClaw schedules remain reference material.
