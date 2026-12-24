"""OHLCV CSV/JSON loaders, event loaders, and built-in historical-style sample datasets."""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import random
from pathlib import Path

from .models import Bar, Dataset, EventPin, RegimeZone


def _parse_float(value: str | float | int | None, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).strip().replace(",", "").replace("$", "")
    return float(cleaned) if cleaned else default


def load_csv_text(
    text: str,
    *,
    title: str = "Market Playback",
    subtitle: str = "",
    symbol: str = "CUSTOM",
    currency: str = "$",
    events: list[EventPin] | None = None,
    regimes: list[RegimeZone] | None = None,
) -> Dataset:
    """Parse OHLCV CSV text into a Dataset."""
    reader = csv.DictReader(io.StringIO(text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV input has no header row.")
    bars: list[Bar] = []
    for row in reader:
        norm = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in row.items() if k}
        date_val = norm.get("date") or norm.get("time") or norm.get("timestamp") or ""
        if not date_val:
            continue
        open_p = _parse_float(norm.get("open"))
        high_p = _parse_float(norm.get("high"), open_p)
        low_p = _parse_float(norm.get("low"), open_p)
        close_p = _parse_float(norm.get("close"), open_p)
        vol = _parse_float(norm.get("volume"), 0.0)
        bars.append(Bar(date=date_val, open=open_p, high=high_p, low=low_p, close=close_p, volume=vol))
    if not bars:
        raise ValueError("No valid OHLCV rows found in CSV input.")
    return Dataset(
        bars=bars,
        title=title,
        subtitle=subtitle,
        symbol=symbol,
        currency=currency,
        events=list(events or []),
        regimes=list(regimes or []),
    )


def load_csv(
    path: str | Path,
    *,
    title: str | None = None,
    subtitle: str = "",
    symbol: str | None = None,
    currency: str = "$",
    events: list[EventPin] | None = None,
    regimes: list[RegimeZone] | None = None,
) -> Dataset:
    """Load an OHLCV CSV file."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    return load_csv_text(
        text,
        title=title or p.stem.replace("_", " ").replace("-", " ").title(),
        subtitle=subtitle,
        symbol=symbol or p.stem.upper()[:10],
        currency=currency,
        events=events,
        regimes=regimes,
    )


def load_events_csv_text(text: str) -> list[EventPin]:
    """Parse event annotations CSV text (date,label,kind[,subtitle])."""
    if not text.strip():
        return []
    reader = csv.DictReader(io.StringIO(text.strip()))
    events: list[EventPin] = []
    for row in reader:
        norm = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in row.items() if k}
        date_val = norm.get("date") or norm.get("time") or ""
        label_val = norm.get("label") or norm.get("title") or ""
        if not date_val or not label_val:
            continue
        events.append(
            EventPin(
                date=date_val,
                label=label_val,
                kind=norm.get("kind") or "default",
                subtitle=norm.get("subtitle") or "",
            )
        )
    return events


def load_events_csv(path: str | Path) -> list[EventPin]:
    """Load event annotations from a CSV file."""
    return load_events_csv_text(Path(path).read_text(encoding="utf-8"))


def load_json(path: str | Path) -> Dataset:
    """Load a Dataset from JSON (either object with 'bars' or a list of OHLCV dicts)."""
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        bar_dicts = raw
        meta: dict = {}
    elif isinstance(raw, dict):
        bar_dicts = raw.get("bars") or raw.get("data") or []
        meta = raw
    else:
        raise ValueError("JSON must be a list of OHLCV bars or a dataset object.")

    bars: list[Bar] = []
    for item in bar_dicts:
        bars.append(
            Bar(
                date=str(item["date"]),
                open=_parse_float(item["open"]),
                high=_parse_float(item["high"]),
                low=_parse_float(item["low"]),
                close=_parse_float(item["close"]),
                volume=_parse_float(item.get("volume", 0.0)),
            )
        )

    events = [
        EventPin(
            date=str(e["date"]),
            label=str(e["label"]),
            kind=str(e.get("kind", "default")),
            subtitle=str(e.get("subtitle", "")),
        )
        for e in meta.get("events", [])
    ]
    regimes = [
        RegimeZone(
            start_date=str(r["start_date"]),
            end_date=str(r["end_date"]),
            label=str(r["label"]),
            kind=str(r.get("kind", "neutral")),
        )
        for r in meta.get("regimes", [])
    ]

    return Dataset(
        bars=bars,
        title=str(meta.get("title") or p.stem.replace("_", " ").replace("-", " ").title()),
        subtitle=str(meta.get("subtitle", "")),
        symbol=str(meta.get("symbol") or p.stem.upper()[:10]),
        currency=str(meta.get("currency", "$")),
        events=events,
        regimes=regimes,
    )


def dataset_to_csv_text(dataset: Dataset) -> str:
    """Serialize Dataset bars to CSV text (used by Studio UI)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "open", "high", "low", "close", "volume"])
    for b in dataset.bars:
        writer.writerow([b.date, f"{b.open:.2f}", f"{b.high:.2f}", f"{b.low:.2f}", f"{b.close:.2f}", f"{b.volume:.0f}"])
    return buf.getvalue()


def events_to_csv_text(events: list[EventPin]) -> str:
    """Serialize EventPins to CSV text (used by Studio UI)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "label", "kind"])
    for e in events:
        writer.writerow([e.date, e.label, e.kind])
    return buf.getvalue()


def _trading_dates(start: dt.date, count: int) -> list[str]:
    dates: list[str] = []
    cur = start
    while len(dates) < count:
        if cur.weekday() < 5:
            dates.append(cur.isoformat())
        cur += dt.timedelta(days=1)
    return dates


def _generate_bars(
    *,
    start_date: dt.date,
    start_price: float,
    regimes_spec: list[tuple[int, float, float, float]],
    base_volume: float,
    seed: int,
) -> list[Bar]:
    """Generate realistic OHLCV bars from piecewise (length, drift, volatility, vol_mult) segments."""
    rng = random.Random(seed)
    total = sum(seg[0] for seg in regimes_spec)
    dates = _trading_dates(start_date, total)
    bars: list[Bar] = []
    price = start_price
    idx = 0
    for seg_len, drift, vol, vol_mult in regimes_spec:
        for step in range(seg_len):
            gap = rng.gauss(0.0, vol * 0.28)
            open_p = max(1.0, price * (1.0 + gap))
            # Mild oscillation + fat-tail shock chance for realistic candle structure
            wave = math.sin(idx * 0.31) * vol * 0.18
            ret = drift + wave + rng.gauss(0.0, vol)
            if rng.random() < 0.08:
                ret += rng.choice([-1.0, 1.0]) * vol * 1.15
            close_p = max(1.0, open_p * (1.0 + ret))
            body_hi = max(open_p, close_p)
            body_lo = min(open_p, close_p)
            wick_up = abs(rng.gauss(0.0, vol * 0.65)) * body_hi
            wick_dn = abs(rng.gauss(0.0, vol * 0.65)) * body_lo
            high_p = body_hi + wick_up
            low_p = max(0.5, body_lo - wick_dn)

            move_intensity = 1.0 + min(3.0, abs(ret) / max(vol, 1e-4) * 0.65)
            # Peak volume near regime transitions
            edge_boost = 1.25 if step < 4 else 1.0
            volume = base_volume * vol_mult * move_intensity * edge_boost * rng.uniform(0.78, 1.32)

            bars.append(
                Bar(
                    date=dates[idx],
                    open=round(open_p, 2),
                    high=round(high_p, 2),
                    low=round(low_p, 2),
                    close=round(close_p, 2),
                    volume=round(volume, 0),
                )
            )
            price = close_p
            idx += 1
    return bars


def _build_market_crash() -> Dataset:
    bars = _generate_bars(
        start_date=dt.date(2020, 1, 2),
        start_price=3240.0,
        regimes_spec=[
            (32, 0.0022, 0.0075, 1.0),   # Steady pre-shock advance
            (22, -0.0175, 0.0290, 2.7),  # Acute liquidity crash
            (10, 0.0015, 0.0240, 2.3),   # Capitulation & policy floor
            (46, 0.0085, 0.0120, 1.45),  # V-shaped liquidity recovery
            (18, 0.0038, 0.0085, 1.15),  # New highs breakout
        ],
        base_volume=3_800_000_000,
        seed=202003,
    )
    return Dataset(
        bars=bars,
        title="Liquidity Shock & V-Shaped Recovery",
        subtitle="Broad Equity Index · Daily OHLCV · Crisis to Breakout",
        symbol="SPX",
        currency="$",
        events=[
            EventPin(date=bars[33].date, label="Liquidity Shock", kind="crash"),
            EventPin(date=bars[54].date, label="Emergency Rate Cut", kind="rate_cut"),
            EventPin(date=bars[82].date, label="Trend Reclaim", kind="breakout"),
            EventPin(date=bars[114].date, label="New All-Time High", kind="milestone"),
        ],
        regimes=[
            RegimeZone(start_date=bars[32].date, end_date=bars[56].date, label="CRASH REGIME", kind="crash"),
            RegimeZone(start_date=bars[64].date, end_date=bars[110].date, label="RECOVERY RALLY", kind="rally"),
        ],
    )


def _build_tech_bubble() -> Dataset:
    bars = _generate_bars(
        start_date=dt.date(1999, 10, 1),
        start_price=2750.0,
        regimes_spec=[
            (26, 0.0055, 0.0110, 1.15),  # Accumulation & breakout
            (32, 0.0135, 0.0185, 1.95),  # Parabolic euphoria melt-up
            (10, -0.0035, 0.0240, 2.35), # Blow-off top distribution
            (30, -0.0145, 0.0255, 2.50), # Valuation reckoning leg 1
            (16, 0.0055, 0.0165, 1.60),  # Dead-cat relief bounce
            (22, -0.0115, 0.0190, 1.85), # Secondary unwind
        ],
        base_volume=1_650_000_000,
        seed=200003,
    )
    return Dataset(
        bars=bars,
        title="Tech Mania & Valuation Reckoning",
        subtitle="Growth Composite · Parabolic Melt-Up to Unwind",
        symbol="NDX",
        currency="$",
        events=[
            EventPin(date=bars[27].date, label="Retail Inflow Surge", kind="breakout"),
            EventPin(date=bars[59].date, label="Euphoria Peak", kind="bubble"),
            EventPin(date=bars[72].date, label="Earnings Shock", kind="crash"),
            EventPin(date=bars[112].date, label="Relief Bounce Fails", kind="crash"),
        ],
        regimes=[
            RegimeZone(start_date=bars[26].date, end_date=bars[62].date, label="PARABOLIC MANIA", kind="bubble"),
            RegimeZone(start_date=bars[68].date, end_date=bars[102].date, label="UNWIND PHASE", kind="crash"),
        ],
    )


def _build_commodity_surge() -> Dataset:
    bars = _generate_bars(
        start_date=dt.date(2023, 10, 2),
        start_price=1860.0,
        regimes_spec=[
            (30, 0.0018, 0.0070, 0.95),  # Tight base consolidation
            (22, 0.0078, 0.0115, 1.65),  # Supply shock breakout
            (18, 0.0005, 0.0085, 1.15),  # High-level flag digestion
            (28, 0.0092, 0.0135, 2.05),  # Reserve accumulation surge
            (18, 0.0025, 0.0110, 1.50),  # Elevated price discovery
        ],
        base_volume=245_000_000,
        seed=202404,
    )
    return Dataset(
        bars=bars,
        title="Gold & Commodity Supply Shock Breakout",
        subtitle="Spot Bullion · Base Accumulation to Reserve Rush",
        symbol="XAU",
        currency="$",
        events=[
            EventPin(date=bars[31].date, label="Range Breakout", kind="breakout"),
            EventPin(date=bars[52].date, label="Central Bank Bid", kind="rate_cut"),
            EventPin(date=bars[74].date, label="Supply Squeeze", kind="bubble"),
            EventPin(date=bars[102].date, label="Record Settlement", kind="milestone"),
        ],
        regimes=[
            RegimeZone(start_date=bars[30].date, end_date=bars[52].date, label="BREAKOUT LEG", kind="rally"),
            RegimeZone(start_date=bars[70].date, end_date=bars[100].date, label="RESERVE SURGE", kind="bubble"),
        ],
    )


def _build_rate_cycle() -> Dataset:
    bars = _generate_bars(
        start_date=dt.date(2022, 6, 1),
        start_price=118.5,
        regimes_spec=[
            (28, -0.0042, 0.0105, 1.35), # Hawkish repricing
            (22, -0.0055, 0.0125, 1.70), # Yield curve inversion trough
            (24, 0.0012, 0.0085, 1.10),  # Policy pause basing
            (36, 0.0068, 0.0100, 1.55),  # Dovish pivot rally
        ],
        base_volume=410_000_000,
        seed=202311,
    )
    return Dataset(
        bars=bars,
        title="Central Bank Tightening & Pivot Cycle",
        subtitle="Long-Duration Treasury Proxy · Rate Shock to Pivot",
        symbol="TLT",
        currency="$",
        events=[
            EventPin(date=bars[18].date, label="75 bps Hike", kind="crash"),
            EventPin(date=bars[49].date, label="Yield Peak Trough", kind="milestone"),
            EventPin(date=bars[75].date, label="Dovish Pivot Signal", kind="rate_cut"),
        ],
        regimes=[
            RegimeZone(start_date=bars[16].date, end_date=bars[50].date, label="TIGHTENING", kind="crash"),
            RegimeZone(start_date=bars[74].date, end_date=bars[106].date, label="PIVOT RALLY", kind="rate_cut"),
        ],
    )


_SAMPLE_BUILDERS = {
    "market-crash": _build_market_crash,
    "tech-bubble": _build_tech_bubble,
    "commodity-surge": _build_commodity_surge,
    "rate-cycle": _build_rate_cycle,
}


def list_sample_datasets() -> list[str]:
    """Return built-in sample dataset names."""
    return list(_SAMPLE_BUILDERS.keys())


def get_sample_dataset(name: str) -> Dataset:
    """Return a built-in historical-style Dataset by name."""
    key = name.strip().lower()
    if key not in _SAMPLE_BUILDERS:
        available = ", ".join(sorted(_SAMPLE_BUILDERS))
        raise KeyError(f"Unknown sample dataset '{name}'. Available: {available}")
    return _SAMPLE_BUILDERS[key]()
