# Polling Strategy (proposal; limits NOT yet measured against live Steam)

| Parameter | Value | Reason |
|---|---|---|
| Interval per tracked app | 300 s | Charts need trends, not ticks. 4 apps = 4 requests per 5 min. Tunable after live measurement. |
| Spacing between requests in a cycle | 1 s | Never burst. |
| Jitter | +/-10% | Avoid fixed-second patterns. |
| HTTP timeout | 10 s | Failure stored as TIMEOUT. |
| On 429 | Stop the cycle, wait max(Retry-After, interval), cap 900 s | Respect the server. |
| On whole-cycle failure | Exponential backoff 2x per consecutive bad cycle, cap 900 s | Do not hammer a failing service. |
| Ranking probe | hourly | One request per hour. |
| Names/metadata | on demand, cached | Store API reportedly ~200 req / 5 min / IP. |

Rules: a failed poll is stored as a typed gap (count NULL). Nothing is interpolated or zero-filled. Peaks between samples are invisible; resolution equals the interval.

Open until live data exists: whether Steam throttles GetNumberOfCurrentPlayers, how often Valve refreshes the value (polling faster than that is waste), and whether the ranking endpoint needs a key.
