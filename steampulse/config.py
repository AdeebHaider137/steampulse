"""Tracked apps and polling policy. App IDs are confirmed by the probe at runtime."""
import os

USER_AGENT = "SteamPulse/0.1 (personal project; contact: owner)"

# Public hosts. Overridable so tests/probes can target a local fake server.
STEAM_API_BASE = os.environ.get("STEAMPULSE_API_BASE", "https://api.steampowered.com")
STEAM_STORE_BASE = os.environ.get("STEAMPULSE_STORE_BASE", "https://store.steampowered.com")

# expected_name_contains is only a SANITY CHECK of the store's own name for the App ID.
# The App ID is the identity; the name is never used to look anything up.
TRACKED_APPS = [
    {"app_id": 1465360, "expected_name_contains": "SnowRunner", "note": "SnowRunner"},
    {"app_id": 1091500, "expected_name_contains": "Cyberpunk 2077", "note": "Cyberpunk 2077"},
    # "GTA V" is two Steam apps. Both tracked; the user decides which one the UI treats as canonical.
    {"app_id": 271590, "expected_name_contains": "Grand Theft Auto V", "note": "GTA V Legacy (unlisted on store)"},
    {"app_id": 3240220, "expected_name_contains": "Grand Theft Auto V", "note": "GTA V Enhanced"},
]

PROVIDER_PLAYERS = "steam-webapi-current-players"
PROVIDER_STORE = "steam-store-appdetails"
PROVIDER_RANKING = "steam-webapi-most-played"

# Polling policy (see docs/POLLING_STRATEGY.md)
POLL_INTERVAL_S = 300          # 5 min per tracked app
MIN_SPACING_S = 1.0            # pause between two requests to Steam
JITTER_FRACTION = 0.10
HTTP_TIMEOUT_S = 10.0
BACKOFF_MAX_S = 900
RANKING_INTERVAL_S = 3600
