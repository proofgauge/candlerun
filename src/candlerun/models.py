"""Data models for candlerun."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

from ._timeline import Timeline

_Row = TypeVar("_Row")


class _FileRows(list[_Row]):
    """Remember a file even for an empty list, without serializing its path as chart data."""

    def __init__(self, rows: Iterable[_Row], source: Path | None = None):
        super().__init__(rows)
        self.source = source

    def copy(self) -> _FileRows[_Row]:
        return _FileRows(self, self.source)


@dataclass(frozen=True)
class Bar:
    """A single OHLCV market bar."""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def __post_init__(self) -> None:
        if not self.date.strip():
            raise ValueError("Every bar needs a date or time")
        if not all(math.isfinite(n) for n in (self.open, self.high, self.low, self.close, self.volume)):
            raise ValueError(f"Non-finite OHLCV value at {self.date}")
        if self.high < max(self.open, self.close):
            object.__setattr__(self, "high", max(self.open, self.close))
        if self.low > min(self.open, self.close):
            object.__setattr__(self, "low", min(self.open, self.close))
        if self.volume < 0:
            object.__setattr__(self, "volume", 0.0)

    @property
    def is_up(self) -> bool:
        return self.close >= self.open


@dataclass(frozen=True)
class EventPin:
    """An annotated market event pinned to a date."""

    date: str
    label: str
    kind: str = "default"  # crash | rate_cut | breakout | bubble | milestone | default
    subtitle: str = ""


@dataclass(frozen=True)
class RegimeZone:
    """A shaded horizontal date span highlighting a market regime."""

    start_date: str
    end_date: str
    label: str
    kind: str = "neutral"  # crash | rally | bubble | rate_cut | neutral


@dataclass
class Dataset:
    """Complete OHLCV series with metadata, events, and regime zones."""

    bars: list[Bar]
    title: str = "Market Playback"
    subtitle: str = ""
    symbol: str = "INDEX"
    currency: str = "$"
    events: list[EventPin] = field(default_factory=list)
    regimes: list[RegimeZone] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.bars:
            raise ValueError("Dataset must contain at least one OHLCV bar.")
        self._timeline = Timeline([bar.date for bar in self.bars])
        original = self.bars
        ordered = (original[i] for i in self._timeline.order)
        self.bars = _FileRows(ordered, original.source) if isinstance(original, _FileRows) else list(ordered)

    def input_paths(self) -> tuple[Path, ...]:
        """File origins retained by the loaders, including separately loaded event rows."""
        return tuple(
            rows.source for rows in (self.bars, self.events)
            if isinstance(rows, _FileRows) and rows.source is not None
        )


@dataclass
class ChartConfig:
    """Rendering and animation configuration."""

    width: int = 1280
    height: int = 720
    fps: int = 24
    duration: float = 6.0
    theme: str = "bloomberg-terminal"
    sma_periods: tuple[int, ...] = (20,)
    ema_periods: tuple[int, ...] = (50,)
    show_bollinger: bool = False
    bollinger_period: int = 20
    bollinger_std: float = 2.0
    show_volume: bool = True
    show_hud: bool = True
    show_events: bool = True
    show_regimes: bool = True
    transparent: bool = False
    supersample: int = 2
    intro_bars: int = 12
    visible_bars: int | None = None
    watermark: str = ""
