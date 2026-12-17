"""Where Gemini's free tier may be used.

Google's Gemini API terms allow only paid use for apps offered to people in the EEA, Switzerland or the UK, so
the Gemini features (photo reading, and the fallback reader for typed meals) are off for them. Two good-faith
signals: a country header from the hosting edge, when there is one, and the browser's time zone, which the app
sends with AI requests. Every "Europe/..." zone counts, which also turns Gemini off in some countries outside
those regions; that is the safe side.
"""

from fastapi import Request

# EU 27, the rest of the EEA (Iceland, Liechtenstein, Norway), Switzerland, and the UK with its Crown
# Dependencies and Gibraltar.
BLOCKED_COUNTRIES = frozenset(
    [
        "AT",
        "BE",
        "BG",
        "HR",
        "CY",
        "CZ",
        "DK",
        "EE",
        "FI",
        "FR",
        "DE",
        "GR",
        "HU",
        "IE",
        "IT",
        "LV",
        "LT",
        "LU",
        "MT",
        "NL",
        "PL",
        "PT",
        "RO",
        "SK",
        "SI",
        "ES",
        "SE",
        "IS",
        "LI",
        "NO",
        "CH",
        "GB",
        "GG",
        "JE",
        "IM",
        "GI",
    ]
)
BLOCKED_ZONE_PREFIXES = ("Europe/",)
BLOCKED_ZONES = frozenset(
    {
        "Atlantic/Reykjavik",
        "Atlantic/Canary",
        "Atlantic/Madeira",
        "Atlantic/Azores",
        "Atlantic/Faroe",
        "Atlantic/Faeroe",
        "Arctic/Longyearbyen",
        "Africa/Ceuta",
        "GB",
        "GB-Eire",
        "Eire",
        "Iceland",
        "Portugal",
        "Poland",
    }
)
COUNTRY_HEADERS = ("cf-ipcountry", "x-vercel-ip-country")
ZONE_HEADER = "x-time-zone"


def zone_blocked(zone: str) -> bool:
    zone = zone.strip()
    return zone.startswith(BLOCKED_ZONE_PREFIXES) or zone in BLOCKED_ZONES


def gemini_allowed(request: Request) -> bool:
    for header in COUNTRY_HEADERS:
        if request.headers.get(header, "").strip().upper() in BLOCKED_COUNTRIES:
            return False
    return not zone_blocked(request.headers.get(ZONE_HEADER, ""))
