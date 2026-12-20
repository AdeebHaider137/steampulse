# Milestone 1 Report: Data Pipeline Proof

Date: 2026-12-19. Status: **pipeline built and tested; live Steam verification NOT yet done.**

## The limit that matters
The environment this was built in has no outbound internet for code execution. So **no Steam endpoint was called by this code**. Nothing below is claimed as "works against Steam". What is proven: the pipeline's behaviour over real HTTP against a local fixture server with synthetic numbers. What remains: one command on your machine (`python -m steampulse.probe`) which produces the live verification mechanically.

## 1. App ID verification (legitimate source: Steam store pages, found via web search)
| Game | App ID | Evidence | Result |
|---|---|---|---|
| SnowRunner | 1465360 | store.steampowered.com/app/1465360/SnowRunner | Confirmed |
| Cyberpunk 2077 | 1091500 | store.steampowered.com/app/1091500/Cyberpunk_2077 | Confirmed |
| GTA V Legacy | 271590 | store page titled "Grand Theft Auto V Legacy", notice says it is unlisted on the store | Confirmed, but not what "GTA V" means today |
| GTA V Enhanced | 3240220 | store page "Grand Theft Auto V Enhanced" | Confirmed |

**Finding:** "GTA V" is now two Steam apps with separate player counts. I track both. Please tell me which the app should treat as "GTA V" (or show both). The runtime probe also checks each ID against the store's own name for it.

## 2. What was built (backend/, Python stdlib only)
- `steam_client.py`: current players, store app name, most-played ranking. Every failure is a typed status (TIMEOUT, RATE_LIMITED, ERROR, NOT_FOUND, MALFORMED), raw payload kept.
- `db.py`: SQLite schema mirroring the PostgreSQL design. CHECK constraints make fabrication impossible at the database level: a count exists only when status is OK, never negative, provenance limited to the four classes.
- `collector.py`: polling cycle, spacing, backoff, rate-limit abort, ranking fetch.
- `probe.py`: live verification tool; verdicts computed from responses.
- `cli.py`: collect / history / peak / coverage.
- `api.py`: FastAPI endpoints (health, games, current, history, peaks, coverage, charts/top). **Not executed**: FastAPI is not installed here and there is no network to install it.

## 3. Test results (24 tests, all pass)
Run: `python3 -m unittest discover -s tests -t . -v`

Covered: response parsing (including 0 players as a legitimate value, and 8 malformed shapes never becoming OK); HTTP success; unknown app; 429 with Retry-After; HTTP 500; timeout; non-JSON body; missing field; negative count; connection refused; app-name lookup; ranking OK/unexpected shape/403; DB constraints rejecting fabricated rows; history, hourly rollup, observed peak and coverage; four-game cycles with provenance; history accumulating over cycles; outage stored as gaps not zeros; rate-limit cycle abort and backoff; recovery after outage; ranking storage with raw kept; probe logic reporting both success and failure honestly.

All counts in these tests (111, 222, 333, 444) are synthetic fixtures served from localhost.

## 4. Demonstration of storage and retrieval (FIXTURE data, not Steam)
`python3 -m tests.demo_fixture` ran 3 successful cycles and 1 failed cycle, then read history back from the database:
- raw history returned 3 OK readings plus 1 ERROR reading with count `null`, each with UTC timestamp, provider and provenance `OWN_COLLECTED`
- coverage `{OK: 3, ERROR: 1}`
- observed peak labelled "not an all-time record", provenance DERIVED
- hourly rollup provenance DERIVED, built from OK samples only

## 5. Verified endpoints
| Endpoint | Status |
|---|---|
| GetNumberOfCurrentPlayers (api.steampowered.com) | DOCUMENTED, not yet verified live; key requirement unverified |
| Store appdetails (cc=in) | REPORTED by community, not verified live |
| GetMostPlayedGames | REPORTED by community, not verified live; exact shape assumed, parser fails safe |
| Rate limits | UNKNOWN until the live probe runs |

## 6. How to complete live verification (your machine, about 2 minutes)
```
cd backend
python -m steampulse.probe            # writes docs/verification/probe-<time>.md/.json
python -m steampulse.cli collect --once --ranking
python -m steampulse.cli history 1465360
python -m unittest discover -s tests -t .
```
Send me the generated `probe-*.md` (and `.json` if anything is NOT VERIFIED). I will then update DATA_SOURCES.md from it, adjust the parser if the ranking shape differs, and tune polling.

For continuous collection: `python -m steampulse.cli collect --loop` (leave running; each cycle appends readings).

## 7. Limitations and risks
- Live behaviour unproven (above). The ranking endpoint may need a key or have a different shape.
- Counts exclude players not connected to Steam. Resolution equals the polling interval.
- History begins when collection begins. A laptop that sleeps creates gaps, which are recorded as absent rows, not filled. A 24h run is needed to judge reliability.
- The "observed peak" is not an all-time peak.
- SQLite is for development; PostgreSQL port is planned for the backend phase.
- GTA V ambiguity (two App IDs).

## 8. Recommended next phase
1. Run the probe; share results (blocking).
2. Run the collector for 24 to 48 hours on your machine; measure CPU, memory, DB growth to size a VPS.
3. Then Phase 2: PostgreSQL port, run the FastAPI layer, rollup job, Docker compose.
4. Android project setup only after the data has proven stable.
