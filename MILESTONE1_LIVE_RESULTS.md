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

Hourly ranking collection has not yet been demonstrated.

## Continuous collection

- Start: 2026-12-20 13:48:29 UTC
- Latest reported cycle: 2026-12-22 14:44:36 UTC
- Elapsed: approximately 48 hours 56 minutes
- Complete successful log cycles: 585
- Failed or incomplete log cycles: 0
- Successful readings per cycle: 4

Expected readings from these 585 cycles: 2340.

## AWS resources
Observed on 2026-12-22:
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

Note: Database collection runs exceed the 585 continuous
collector log cycles. Reconcile the additional four runs
against earlier probe and one-shot collection operations.

## Outstanding work
1. Reconcile database records with collection logs.
2. Verify ranking scheduling.
3. Migrate SQLite data losslessly to PostgreSQL.
4. Implement and test FastAPI.
5. Implement historical aggregation.
6. Prepare Docker Compose deployment.

Do not delete or modify the original SQLite production database
until PostgreSQL migration and reconciliation are verified.
