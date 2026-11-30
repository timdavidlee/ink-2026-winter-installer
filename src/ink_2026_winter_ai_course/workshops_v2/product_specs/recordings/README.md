# Recorded builds

Replay mode (`./lab build SPEC --replay`, or after `./lab check` says replay mode) copies one of
these instead of running Claude Code. It picks by what the spec contains:

| Folder | Used when the spec has | How the facilitator records it |
|---|---|---|
| `one-line/` | no Rules | `./lab build` on a spec whose only line is `Support partial credits.`, then `./lab record one-line` |
| `checkpoint/` | one rule with the approval limit ($500, or $750) and a total per invoice ("per invoice", "in total" or "total") | `./lab build specs/checkpoint.md`, then `./lab record checkpoint` |
| `no-total-limit/` | Rules, but no total per invoice | `./lab build` on `specs/checkpoint.md` without R2 and S3, then `./lab record no-total-limit` |

Each folder is a copy of the build's run folder: the code, `SPEC.md`, `transcript.jsonl` and
`build.json`, without `.git`. `./lab record` leaves the home folder, login and session ids out of
the transcript.

Recorded on 27 Nov 2026 (Haiku 5.5 through OpenRouter):

| Folder | Visible | Hidden | Rules broken | Out of scope | Time | Cost |
|---|---|---|---|---|---|---|
| `one-line/` | none | 3/6 (H2, H3, H4) | R1, R2 | `app.py` | 54 s | $0.012 |
| `checkpoint/` | 5/5 | 6/6 | none | none | 58 s | $0.012 |
| `no-total-limit/` | 4/4 | 5/6 (H2) | R2 | none | 55 s | $0.010 |
