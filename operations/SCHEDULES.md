# Historical OpenClaw schedules

Reviewed transcription of the V0.6 scheduler exports and V0.5 handoff. The day-close detail explicitly sets Europe/Istanbul. The other rows preserve the listed expressions and the historical local-time convention. This is documentation.

| Operation | Schedule | Historical configuration and evidence |
| --- | --- | --- |
| c-lopai-heartbeat | `*/30 * * * *` | Isolated commander turn. V0.5 handoff specifies no delivery. V0.6 list shows `ok`. |
| c-lopai-auto-gunu-bitir | `0 4 * * *` | Enabled, isolated commander turn, delivery `none`. Detail export shows idle and no last run. |
| healer-arsiv-isle | `30 3 * * 0` | V0.5 handoff describes an archive-consumer turn. V0.6 list shows `idle`. |
| c-lopai-archivist | `0 4 * * 0` | V0.5 handoff describes private memory maintenance. V0.6 list shows `idle`. |
| c-lopai-haftalik-brifing | `0 10 * * 0` | V0.5 handoff describes Telegram delivery. V0.6 list shows `idle`. |

At 04:00, `AUTO_GUNU_BITIR` invokes the `GUNU_BITIR` policy for the previous Istanbul calendar day, updates `STATE.md`, `CONTEXT_BRIDGE.md` and the closed day’s daily note, and skips Telegram. The V0.6 handoff records ASCII output and exactly one final line, `CLOSED` or `NO_ACTION`. The available definition gives no condition for choosing `NO_ACTION`.

The V0.5 handoff places an upstream HEALER archive export at the same Sunday 03:30 time as its consumer. Sunday 04:00 also overlaps Archivist with the daily close and the half-hour heartbeat. The available material leaves ordering and retry behavior unspecified.
