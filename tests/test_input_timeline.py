"""File protection, calendar alignment and Studio round trips on fictional data."""

import json
from dataclasses import asdict, replace

import pytest
from PIL import Image

from candlerun import (
    Bar,
    CandleRenderer,
    ChartConfig,
    Dataset,
    EventPin,
    RegimeZone,
    dataset_to_csv_text,
    events_to_csv_text,
    load_csv,
    load_csv_text,
    load_events_csv,
    load_events_csv_text,
    load_json,
    render_gif,
    render_mp4,
    render_png,
    render_webm,
    studio,
)
from candlerun.cli import main

BARS = """date,open,high,low,close,volume
2024-01-08,8,10,7,9,200
2024-01-05,6,9,5,8,100
"""
PINS = """date,label,kind,subtitle
2024-01-06,Field check,default,Weekend
2030-01-01,Future,default,After chart
"""
CFG = ChartConfig(
    width=480, height=270, supersample=1, intro_bars=1, show_volume=False, show_hud=False
)


@pytest.mark.parametrize("destination", ["bars.csv", "bars.json", "events.csv"])
def test_input_survives_explicit_png_export(tmp_path, destination, capsys):
    target = tmp_path / destination
    chart = tmp_path / ("bars.json" if destination == "bars.json" else "bars.csv")
    pins = tmp_path / "events.csv"
    chart.write_text(json.dumps(asdict(load_csv_text(BARS))) if chart.suffix == ".json" else BARS)
    pins.write_text(PINS)
    before = {p: p.read_bytes() for p in (chart, pins)}
    assert (
        main(["render", "-i", str(chart), "-e", str(pins), "--format", "png", "-o", str(target)])
        == 2
    )
    assert "input" in capsys.readouterr().err
    assert {p: p.read_bytes() for p in before} == before

    ds = load_json(chart) if chart.suffix == ".json" else load_csv(chart)
    ds.events = load_events_csv(pins)
    with pytest.raises(ValueError, match="input"):
        render_png(ds, CFG, target)
    assert {p: p.read_bytes() for p in before} == before
    assert json.loads(json.dumps(asdict(ds))) == asdict(
        load_csv_text(BARS, events=load_events_csv_text(PINS), title=ds.title, symbol=ds.symbol)
    )


@pytest.mark.parametrize("writer", [render_png, render_gif, render_mp4, render_webm])
def test_all_writers_protect_both_sources_before_encoding(tmp_path, writer, monkeypatch):
    chart = tmp_path / "bars.csv"
    pins = tmp_path / "events.csv"
    chart.write_text(BARS)
    pins.write_text("date,label\n")
    ds = load_csv(chart, events=load_events_csv(pins))
    monkeypatch.setenv("PATH", "")
    for path in (chart, pins):
        with pytest.raises(ValueError, match="input"):
            writer(ds, CFG, path)
    assert chart.read_text() == BARS
    assert pins.read_text() == "date,label\n"
    assert not list(tmp_path.glob(".candlerun-*"))


@pytest.mark.parametrize("method", ["hardlink_to", "symlink_to"])
def test_output_aliases_preserve_input(tmp_path, method):
    chart = tmp_path / "bars.csv"
    alias = tmp_path / "chart.png"
    chart.write_text(BARS)
    try:
        getattr(alias, method)(chart)
    except (OSError, NotImplementedError):
        pytest.skip("Links unavailable on this filesystem")
    with pytest.raises(ValueError, match="output"):
        render_png(load_csv(chart), CFG, alias)
    hidden = alias.parent / "new" / ".." / alias.name
    with pytest.raises(ValueError, match="output"):
        render_png(load_csv(chart), CFG, hidden)
    assert not (alias.parent / "new").exists()
    assert alias.samefile(chart) and chart.read_text() == BARS


def test_session_gaps_and_intersections():
    ds = load_csv_text(BARS, events=load_events_csv_text(PINS))
    assert [b.close for b in ds.bars] == [8, 9]
    ds.bars.reverse()
    ds.events.extend([EventPin("2024-01-04", "Early"), EventPin("2024-01-05", "Opening")])
    ds.regimes = [
        RegimeZone("2024-01-01", "2024-01-06", "First"),
        RegimeZone("2024-01-06", "2024-01-07", "Weekend"),
        RegimeZone("2024-01-08", "2030-01-01", "Last"),
        RegimeZone("2030-01-01", "2030-02-01", "Future"),
    ]
    series = CandleRenderer(ds, CFG).series
    assert [b.close for b in ds.bars] == [9, 8]
    assert series.closes == [8, 9]
    assert [(i, e.label) for i, e in series.indexed_events] == [(0, "Opening"), (1, "Field check")]
    assert [(i, j, z.label) for i, j, z in series.indexed_regimes] == [
        (0, 0, "First"),
        (1, 1, "Last"),
    ]


def test_exported_pixels_distinguish_visible_and_outside_pins(tmp_path):
    ds = load_csv_text(BARS)
    events = load_events_csv_text(PINS)
    outside = replace(
        ds,
        events=[events[1], EventPin("2020-01-01", "Before")],
        regimes=[RegimeZone("2030-01-01", "2030-02-01", "Future")],
    )
    marked = replace(ds, events=events)

    def pixels(chart, progress):
        path = render_png(chart, CFG, tmp_path / "chart.png", progress=progress)
        with Image.open(path) as image:
            assert image.size == (480, 270)
            return image.tobytes()

    for progress in (0.0, 1.0):
        plain = pixels(ds, progress)
        assert pixels(outside, progress) == plain
        assert (pixels(marked, progress) != plain) == (progress == 1.0)


def bars(*labels):
    return [Bar(label, 1, 3, 1, 2) for label in labels]


def test_intraday_utc_offsets_and_date_only_labels():
    ds = Dataset(
        bars("2024-02-01T12:00:00+02:00", "2024-02-01T09:45:00Z", "2024-02-01T11:00:00Z"),
        events=[
            EventPin("2024-02-01", "Day"),
            EventPin("2024-02-01T05:00:00-05:00", "Same"),
            EventPin("2024-02-01T09:50:00", "Gap"),
            EventPin("2024-02-01T09:40:00", "Early"),
        ],
        regimes=[RegimeZone("2024-02-01", "2024-02-01", "Whole day")],
    )
    series = CandleRenderer(ds, CFG).series
    assert [b.date for b in ds.bars] == [
        "2024-02-01T09:45:00Z",
        "2024-02-01T12:00:00+02:00",
        "2024-02-01T11:00:00Z",
    ]
    assert [(i, e.label) for i, e in series.indexed_events] == [(0, "Day"), (1, "Same"), (1, "Gap")]
    assert series.indexed_regimes == [(0, 2, ds.regimes[0])]


@pytest.mark.parametrize(
    ("labels", "pin", "order", "indices"),
    [
        (["10", "2", "100"], "3", ["2", "10", "100"], [1]),
        (["10:00", "09:00"], "09:30", ["09:00", "10:00"], [1]),
        (["Red", "Blue"], "Blue", ["Red", "Blue"], [1]),
        (["Red", "Blue"], "Green", ["Red", "Blue"], []),
    ],
)
def test_other_label_conventions(labels, pin, order, indices):
    ds = Dataset(bars(*labels), events=[EventPin(pin, "Marker")])
    assert [b.date for b in ds.bars] == order
    assert [i for i, _ in CandleRenderer(ds, CFG).series.indexed_events] == indices


@pytest.mark.parametrize(
    "times",
    [
        ("2024-01-01T09:30:00Z", "2024-01-01T10:30:00+01:00"),
        ("2024-01-01", "12:30"),
        ("2024-01-01", "Tomorrow"),
        ("1", "1.00"),
    ],
)
def test_reject_ambiguous_bars(times):
    with pytest.raises(ValueError):
        Dataset(bars(*times))


def test_nonfinite_input_preserves_last_export(tmp_path):
    chart = tmp_path / "bars.csv"
    chart.write_text(BARS.replace(",200", ",nan"))
    previous = tmp_path / "chart.png"
    previous.write_bytes(b"previous")
    assert main(["render", "-i", str(chart), "-o", str(previous)]) == 2
    assert previous.read_bytes() == b"previous"


def test_numeric_json_alias_including_zero(tmp_path):
    source = tmp_path / "chart.json"
    source.write_text(
        json.dumps(
            {
                "bars": [
                    {"timestamp": n, "open": 1, "high": 3, "low": 1, "close": 2} for n in [10, 2, 0]
                ],
                "events": [{"time": 0, "label": "Origin"}],
            }
        )
    )
    ds = load_json(source)
    assert [b.date for b in ds.bars] == ["0", "2", "10"]
    assert CandleRenderer(ds, CFG).series.indexed_events == [(0, EventPin("0", "Origin"))]


def test_studio_keeps_precision_and_drops_stale_zones(monkeypatch):
    sample = load_csv_text(BARS, regimes=[RegimeZone("2024-01-05", "2024-01-08", "Example")])
    monkeypatch.setattr(studio, "get_sample_dataset", lambda _: sample)
    original = load_csv_text(
        "\ufefftimestamp,open,high,low,close,volume\n2024-01-05,1.0021,2.0041,1.0011,1.2568,2.5\n"
    )
    pins = [EventPin("2024-01-05", "Arcs", "default", "Blue, green")]
    events_csv = events_to_csv_text(pins).replace("date,", "time,")
    ds, _, _ = studio._build_from_payload(
        {"ohlcv_csv": dataset_to_csv_text(original), "events_csv": events_csv}
    )
    assert ds.bars == original.bars and ds.events == pins and ds.regimes == []
    ds, _, _ = studio._build_from_payload({"events_csv": events_csv})
    assert ds.events == pins and ds.regimes == sample.regimes and sample.events == []
    ds, _, _ = studio._build_from_payload({"ohlcv_csv": dataset_to_csv_text(sample)})
    assert ds.regimes == sample.regimes


def test_split_date_and_time_for_both_bars_and_events():
    rows = "date,time,open,high,low,close\n2024-01-05,16:10,3,4,1,3\n2024-01-05,15:30,2,4,1,2\n"
    pins = "date,time,label\n2024-01-05,15:45,Mid\n2024-01-05,16:45,Late\n"
    ds = load_csv_text(rows, events=load_events_csv_text(pins))
    assert [b.date for b in ds.bars] == ["2024-01-05T15:30", "2024-01-05T16:10"]
    assert CandleRenderer(ds, CFG).series.indexed_events == [(1, ds.events[0])]


@pytest.mark.parametrize(
    "data",
    [
        BARS.replace("2024-01-05,", ","),
        BARS.replace(",8,100", ",,100"),
        BARS.replace("volume", "Close"),
        BARS.replace(",200", ",200,300"),
        PINS,
    ],
)
def test_malformed_bars_are_not_silently_skipped_or_filled(data):
    with pytest.raises(ValueError):
        load_csv_text(data)


def test_invalid_event_and_deleted_studio_rows(monkeypatch):
    with pytest.raises(ValueError, match="label"):
        load_events_csv_text("date,label\n2024-01-05,\n")
    monkeypatch.setattr(studio, "get_sample_dataset", lambda _: load_csv_text(BARS))
    with pytest.raises(ValueError, match="CSV"):
        studio._build_from_payload({"ohlcv_csv": ""})
