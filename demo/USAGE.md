# C-LOPAI Komutan · Karargâh Replay

This is a new deterministic controller built from the V0.5 policy library and V0.6 commander rules. The policies preserve the historical OpenClaw instructions. The replay gives executable behavior to the limited rules below. FIXER, SHAPER and HEALER remain visible as offline roles. MINDER supplies synthetic signals and FORCER acknowledges its current directive. [Commander rules](../policies/AGENTS.md) · [Identity](../policies/IDENTITY.md) · [SOUL](../policies/SOUL.md)

## Run, replay and reset

From `portfolio-release/`, use Python 3.10+ with the standard library.

```powershell
python -B -m demo --fixture demo/fixtures/gunu-bitir.json --output demo/runs/gunu-bitir
python -B -m demo --fixture demo/fixtures/gunu-bitir.json --output demo/runs/gunu-bitir-repeat
python -B -m demo --fixture demo/fixtures/manuel-kapanis.json --output demo/runs/manuel-kapanis
python -B -m unittest discover -s demo/tests -v
```

For a fresh run, choose a new output directory. To recover an interrupted run or safely verify a completed run, use the same fixture and output directory.

```powershell
python -B -m demo --fixture demo/fixtures/gunu-bitir.json --output demo/runs/gunu-bitir --resume
python -B -m demo --fixture demo/fixtures/manuel-kapanis.json --output demo/runs/manuel-kapanis --resume
```

To reset the walkthrough from the release root, remove only its scratch directory and start it again.

```powershell
Remove-Item -LiteralPath 'demo/runs/gunu-bitir' -Recurse
python -B -m demo --fixture demo/fixtures/gunu-bitir.json --output demo/runs/gunu-bitir
```

## Policy executed by the replay

| Source rule | Executable interpretation |
| --- | --- |
| V0.5 heartbeat | **Sense** fixture events and specialist report age. **Interpret** freshness, Tier and remaining deadline time. **Prioritize** using the implemented goal, protocol and attention checks. **Command** through one writer for `STATE.md`, `CONTEXT_BRIDGE.md`, synthetic reports and the delivery collector. **Learn** through the decision trace. Routine heartbeat does not reroute a previously consumed signal. |
| V0.5 deadline and Tier rules | Fresh Tier 1 deadlines with `0 < remaining < 48h` set the Deadline protocol for FORCER. A fresh official Tier 1 deadline with `0 < remaining < 24h` can interrupt immediately. At exactly 24 hours the usual limits apply. At exactly 48 hours the event is a routine briefing item. Past deadlines stay in the report. The demo uses the latest active due time to end Deadline, without a separate completion workflow. |
| V0.5 attention budget | Ordinary active alerts can only be Tier 1. Quiet time is 23:00 inclusive to 07:30 exclusive from `ATTENTION.md`. Interpret the spacing rule as at least one hour between ordinary interruptions, including across midnight. The budget is five collected active alerts per Istanbul date. An official Tier 1 override can bypass quiet time, Odak, spacing and the cap. Its delivery counts toward the cap and resets spacing for subsequent ordinary alerts. |
| V0.5 focus and briefing | Odak runs for at most three hours or until `bitti`. Deadline outranks Odak for the directive, while the user's existing Odak interval still protects against ordinary delivery. Routine MINDER items and deferred alerts are queued for a fixture briefing in 08:00–09:00, once per local day. A briefing has its own limit and leaves the active-alert counter alone. |
| V0.6 closed-day protection | A fixture may seed `initial_closed_day`. Routine heartbeat even after 08:00, a nonurgent deadline and a queued briefing all preserve that state. A new Odak request or a fresh official Tier 1 deadline under 24 hours can reopen it. This exercises the V0.6 guard against the older V0.5 time-of-day reset. |
| V0.6 GUNU_BITIR | `günü bitir`, `gün bitti`, `iyi geceler` and `kapat` (including their ASCII forms) close the current Istanbul date. A fixture `auto_close` event at exactly 04:00 Istanbul closes the previous local date. A non-slot event, repeated close for the same date, or attempt to replace a newer closed day with an older one yields `NO_ACTION`. Close outputs use ASCII. The manual path can collect a confirmation after verified writes. The automatic path yields `CLOSED` or `NO_ACTION` and never attempts a notification. |
| Demo-specific freshness and replay | Within a replay the first occurrence of an event ID wins. Repeats appear in the trace without queuing, writing state or collecting deliveries. A specialist observation is fresh through 60 minutes, stale after that, and missing if unavailable. An absent or old MINDER report never triggers a decision to send. The last accepted report remains available as a snapshot and ages in subsequent heartbeats. |

The fixture uses an ordered `events` array. Each event supplies an `id`, an offset-aware `at`, and a `kind`. A `user` event accepts Turkish focus and close commands. A manual close can set `"delivery_ok": false` to record a simulated failure. The `minder` kind accepts a `report` with `as_of`, `text`, `tier`, optional `deadline` and optional `official`. A missing report uses `null` or omits the field. `heartbeat`, `morning_briefing` and `auto_close` require no report. The replay normalizes times to the historical fixed Istanbul UTC+3 offset and never consults the system clock. Other V0.5 protocols and real scheduling are outside the replay. [Protocols](../policies/PROTOCOLS.md) · [Attention](../policies/ATTENTION.md) · [Goals](../policies/GOALS.md) · [Heartbeat](../policies/HEARTBEAT.md)

## Inspect the Karargâh

- `trace.json` records input, report status, chosen policy, Tier, reason, intended recipient, FORCER directive, state and bridge diffs, close result, and simulated delivery status.
- `outbox.json` records simulated attempts, including `FAILED`. Routine silence, briefing deferral, repeated inputs, and automatic close have no delivery row.
- `STATE.md`, `CONTEXT_BRIDGE.md`, and `memory/YYYY-MM-DD.md` are synthetic outputs. `specialists/{minder,forcer}/CONTEXT_REPORT.md` holds the stubs' reports. The state and bridge can advance after a close, while its daily note and date key stay fixed. [State](../contracts/STATE.md) · [Bridge](../contracts/CONTEXT_BRIDGE.md) · [Report](../contracts/CONTEXT_REPORT.md) · [Records](../contracts/RECORDS.md)

## Durable close and recovery

The date record `state/day-close/YYYY-MM-DD.json` uses key `GUNU_BITIR/Europe-Istanbul/YYYY-MM-DD`. The first accepted request owns that date, across manual and automatic origins and even after a reopen. A synthetic closed-day seed is treated as already closed and creates no historical records. An OS file lock allows one replay writer per workspace. A second writer exits with an error and can retry later.

The writer first records `pending`, replaces `STATE.md`, `CONTEXT_BRIDGE.md` and the dated note in order, and verifies their bytes against the recorded SHA-256 digests. It then publishes `committed` before recording any manual delivery. The digest set describes the files at the close event. A failed manual attempt leaves the close committed and is visible in both the trace and the outbox.

Each file replacement is atomic on the local filesystem. The sequence across files can be interrupted. `run.json` binds the workspace to its fixture and points to the first unfinished event. With `--resume`, the committed prefix is reconstructed in memory and its date records checked. The unfinished event repairs the expected files in place and skips identical bytes. The outbox is a canonical local snapshot, so resuming after it was written cannot add a second delivery row. A different fixture or incompatible date record is rejected. Recovery covers interruption of a cooperating local process with the same replay version and fixture. Power loss, external file edits and shared or network filesystems are outside its guarantees.

## Türkçe örnek

“Odak modu” FORCER direktifini değiştirir. MINDER’ın rutin notu sabah brifingine kalır. Resmî Tier 1 teslimine 24 saatten az kaldığında Komutan bir simüle bildirim üretir. 04:00 otomatik kapanışı önceki günü kapatır, tekrar isteği `NO_ACTION` döner ve sabah heartbeat gece modunu korur. Manuel senaryoda `FAILED` kaydına rağmen gün kapalı kalır.
