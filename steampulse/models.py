from dataclasses import dataclass
from typing import Optional

# Reading status. player_count is non-NULL if and only if status == OK.
OK, NOT_FOUND, RATE_LIMITED, ERROR, TIMEOUT, MALFORMED = (
    "OK", "NOT_FOUND", "RATE_LIMITED", "ERROR", "TIMEOUT", "MALFORMED")
STATUSES = (OK, NOT_FOUND, RATE_LIMITED, ERROR, TIMEOUT, MALFORMED)

# Provenance classes
OWN_COLLECTED, LIVE_FETCH, PROVIDER_HISTORICAL, DERIVED = (
    "OWN_COLLECTED", "LIVE_FETCH", "PROVIDER_HISTORICAL", "DERIVED")
PROVENANCES = (OWN_COLLECTED, LIVE_FETCH, PROVIDER_HISTORICAL, DERIVED)


@dataclass
class Reading:
    app_id: int
    observed_at: str                 # UTC ISO-8601, moment the request was sent
    status: str
    provider_id: str
    provenance: str
    player_count: Optional[int] = None
    latency_ms: Optional[int] = None
    http_status: Optional[int] = None
    raw_payload: Optional[str] = None
    retry_after_s: Optional[float] = None
