"""Day/night collection schedule: frequent in working hours, relaxed otherwise."""

from __future__ import annotations

from datetime import datetime

DAY_START = 7
DAY_END = 20


def is_daytime(when: datetime) -> bool:
    """Weekdays between 07:00 and 20:00 count as day."""
    return when.weekday() < 5 and DAY_START <= when.hour < DAY_END


def interval_minutes(when: datetime, day: int = 45, night: int = 120) -> int:
    if day < 1 or night < 1:
        raise ValueError("intervals must be positive")
    return day if is_daytime(when) else night
