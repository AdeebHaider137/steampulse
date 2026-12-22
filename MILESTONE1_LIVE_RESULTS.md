# SteamPulse – Milestone 1 Live Results

## Environment
- AWS: EC2
- Region: ap-south-1 (Mumbai)
- OS: Amazon Linux 2023
- Instance: t3.small
- Backend: Python
- Database: SQLite

## Automated tests
- Total tests: 24
- Passed: 24
- Failed: 0

## Live Steam API verification
Probe timestamp: 2026-12-20 13:43:38 UTC

All five probe verdicts were VERIFIED:
- players_endpoint_no_key
- app_ids_match_store_names
- invalid_app_not_ok
- cadence_test_clean
- ranking_endpoint_parsed

## Actual player-count readings

| Game | App ID | Players |
|---|---:|---:|
| SnowRunner | 1465360 | 6173 |
| Cyberpunk 2077 | 1091500 | 68712 |
| GTA V Legacy | 271590 | 73653 |
| GTA V Enhanced | 3240220 | 98490 |

These are historical observations from the verification run,
not current player counts.

## Ranking endpoint
- HTTP status: 200
- Entries returned: 100
- Successful parsing: Yes
- Ranking fetches in database snapshot: 1
- The single ranking fetch corresponds to the manual `collect --once --ranking` invocation.
- Hourly ranking scheduling is NOT implemented in the current `collect --loop` path. The `--ranking` CLI flag fetches a ranking once at startup; it does not schedule hourly fetches. The documented hourly policy therefore remains outstanding work.

## Continuous collection

- Start: 2026-12-20 13:48:29.571113 UTC
- Latest uploaded cycle: 2026-12-22 15:15:32.978441 UTC
- Elapsed: approximately 49 hours 27 minutes
- Complete successful continuous log cycles: 588
- Failed or incomplete continuous log cycles: 0
- Successful readings per continuous cycle: 4
- Expected continuous player readings: 2,352

The uploaded collector log contains 588 lines, and all 588 match
`attempted: 4, ok: 4, failed: 0`.

## AWS resources
Observed on 2026-12-22:
- Instance: t3.small
- RAM used: 203 MiB
- RAM available: 1.5 GiB
- Disk used: 1.8 GiB / 20 GiB
- CPU load average: 0.03, 0.01, 0.00

## SQLite snapshot

Integrity check: OK

| Table | Rows |
|---|---:|
| app | 4 |
| collector_run | 589 |
| player_reading | 2356 |
| ranking_entry | 100 |
| ranking_fetch | 1 |

Reconciliation:
- 588 continuous log cycles account for 2,352 player readings.
- The database contains 589 collector runs and 2,356 player readings.
- The additional one run and four readings correspond to the earlier manual `collect --once --ranking` run performed before continuous collection.
- The one ranking fetch and its 100 entries were produced by that manual ranking invocation.

Do not delete or modify the original SQLite production database
until PostgreSQL migration and row-level reconciliation are verified.

## Outstanding work
1. Implement hourly ranking scheduling in continuous mode, or explicitly revise the documented policy.
2. Migrate SQLite data losslessly to PostgreSQL.
3. Implement and test FastAPI.
4. Implement historical aggregation jobs.
5. Prepare Docker Compose deployment and recovery documentation.
6. Reconcile row counts and representative records after migration.

