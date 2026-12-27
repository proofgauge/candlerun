"""Chronological indexing for bars, point annotations and inclusive spans."""

from __future__ import annotations

import datetime as dt
import re
from bisect import bisect_left, bisect_right
from decimal import Decimal

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_CLOCK = re.compile(r"\d{2}:\d{2}")
_NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?")


def _instant(label: str) -> dt.datetime | Decimal | None:
    value = label.strip()
    if _NUMBER.fullmatch(value):
        return Decimal(value)
    if _CLOCK.match(value):
        # Time-only labels describe one session. Use a fixed reference day.
        value = "1970-01-01T" + value
    if _DATE.match(value):
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        instant = dt.datetime.fromisoformat(value)
        if instant.tzinfo is not None:
            instant = instant.astimezone(dt.timezone.utc).replace(tzinfo=None)
        return instant
    return None


class Timeline:
    """Keep original display labels while comparing normalized instants."""

    def __init__(self, labels: list[str]):
        times = [_instant(label) for label in labels]
        if len({type(value) for value in times}) != 1:
            raise ValueError("Use one timestamp convention for all bars")
        self.clock_only = bool(_CLOCK.match(labels[0].strip()))
        if any(bool(_CLOCK.match(label.strip())) != self.clock_only for label in labels):
            raise ValueError("Use one timestamp convention for all bars")
        self.ordered = times[0] is not None
        self.daily = all(_DATE.fullmatch(label.strip()) for label in labels)
        self.order = list(range(len(labels)))
        if self.ordered:
            self.order.sort(key=times.__getitem__)
        self.times = [times[i] for i in self.order]
        self.by_label = {labels[i]: rank for rank, i in enumerate(self.order)}
        distinct = set(self.times) if self.ordered else self.by_label
        if len(distinct) != len(labels):
            raise ValueError("Duplicate bar time. Use a distinct timestamp for each bar.")

    def _key(self, label: str, *, end: bool = False) -> dt.datetime | Decimal | None:
        if bool(_CLOCK.match(label.strip())) != self.clock_only:
            return None
        key = _instant(label)
        if type(key) is not type(self.times[0]):
            return None
        if isinstance(key, dt.datetime):
            if self.daily:
                return dt.datetime.combine(key.date(), dt.time.min)
            if end and _DATE.fullmatch(label.strip()):
                return dt.datetime.combine(key.date(), dt.time.max)
        return key

    def event(self, label: str) -> int | None:
        """Use the next observed bar for an in-range gap, never an outside endpoint."""
        if not self.ordered or label in self.by_label:
            return self.by_label.get(label)
        key = self._key(label)
        if key is None or key > self.times[-1]:
            return None
        if key < self.times[0]:
            # A date-only pin can identify the first intraday session.
            if not _DATE.fullmatch(label.strip()) or self._key(label, end=True) < self.times[0]:
                return None
        return bisect_left(self.times, key)

    def interval(self, start: str, end: str) -> tuple[int, int] | None:
        """Only shade observations that are actually inside the inclusive interval."""
        if self.ordered:
            lo, hi = self._key(start), self._key(end, end=True)
            if lo is None or hi is None:
                return None
            first = bisect_left(self.times, lo)
            last = bisect_right(self.times, hi) - 1
        else:
            if start not in self.by_label or end not in self.by_label:
                return None
            first, last = self.by_label[start], self.by_label[end]
        return (first, last) if first <= last else None
