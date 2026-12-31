from __future__ import annotations

import datetime as dt

try:
    from zoneinfo import ZoneInfo
    ZONA = ZoneInfo("America/Mexico_City")
except Exception:  # sin base de zonas horarias
    ZONA = dt.timezone(dt.timedelta(hours=-6))


def ahora() -> dt.datetime:
    return dt.datetime.now(ZONA)


def hoy() -> dt.date:
    return ahora().date()


def ahora_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
