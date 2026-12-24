"""Comprehensive test suite for candlerun."""

from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

from candlerun import (
    Bar,
    CandleRenderer,
    ChartConfig,
    Dataset,
    EventPin,
    compute_bollinger,
    compute_ema,
    compute_sma,
    create_studio_server,
    dataset_to_csv_text,
    events_to_csv_text,
    format_price,
    format_volume,
    get_sample_dataset,
    get_theme,
    list_sample_datasets,
    list_themes,
    load_csv,
    load_csv_text,
    load_events_csv,
    load_events_csv_text,
    load_json,
    nice_ticks,
    render_frame,
    render_gif,
    render_mp4,
    render_png,
    render_proof_sheet,
    render_webm,
)
from candlerun.cli import main as cli_main


def test_bar_normalization_and_direction() -> None:
    b = Bar(date="2024-01-01", open=100.0, high=95.0, low=110.0, close=105.0, volume=-5.0)
    assert b.high == 105.0
    assert b.low == 100.0
    assert b.volume == 0.0
    assert b.is_up is True

    down = Bar(date="2024-01-02", open=105.0, high=106.0, low=98.0, close=99.0, volume=1000.0)
    assert down.is_up is False


def test_empty_dataset_raises() -> None:
    with pytest.raises(ValueError, match="at least one"):
        Dataset(bars=[])


def test_compute_sma_basic_and_errors() -> None:
    closes = [10.0, 20.0, 30.0, 40.0, 50.0]
    sma3 = compute_sma(closes, 3)
    assert sma3[:2] == [None, None]
    assert sma3[2:] == [pytest.approx(20.0), pytest.approx(30.0), pytest.approx(40.0)]
    assert compute_sma(closes, 10) == [None] * 5
    with pytest.raises(ValueError):
        compute_sma(closes, 0)


def test_compute_ema_basic_and_errors() -> None:
    closes = [10.0, 12.0, 14.0, 16.0, 18.0]
    ema3 = compute_ema(closes, 3)
    assert ema3[:2] == [None, None]
    assert ema3[2] == pytest.approx(12.0)
    assert ema3[3] == pytest.approx(14.0)
    assert ema3[4] == pytest.approx(16.0)
    with pytest.raises(ValueError):
        compute_ema(closes, -2)


def test_compute_bollinger() -> None:
    closes = [100.0, 102.0, 98.0, 104.0, 96.0, 105.0]
    upper, mid, lower = compute_bollinger(closes, period=3, num_std=2.0)
    assert upper[:2] == [None, None]
    for i in range(2, len(closes)):
        assert upper[i] is not None and mid[i] is not None and lower[i] is not None
        assert upper[i] > mid[i] > lower[i]
    with pytest.raises(ValueError):
        compute_bollinger(closes, period=1)


def test_nice_ticks_and_formatters() -> None:
    ticks = nice_ticks(95.0, 215.0, count=6)
    assert len(ticks) >= 3
    assert all(95.0 <= t <= 220.0 for t in ticks)
    assert format_price(3412.56, "$") == "$3,412.6"
    assert format_price(42.125, "$") == "$42.12"
    assert format_price(0.12345, "") == "0.1235"
    assert format_volume(4_250_000_000) == "4.25B"
    assert format_volume(18_400_000) == "18.4M"
    assert format_volume(82_000) == "82K"


def test_all_four_themes_registered() -> None:
    themes = list_themes()
    names = {t.name for t in themes}
    assert {"bloomberg-terminal", "ft-editorial", "tradingview-clean", "wsj-print"}.issubset(names)
    for name in names:
        t = get_theme(name)
        assert len(t.pin_color("crash")) == 3
        assert len(t.regime_fill("rally")) == 4
    with pytest.raises(KeyError):
        get_theme("nonexistent-theme")


def test_sample_datasets_deterministic_and_complete() -> None:
    samples = list_sample_datasets()
    assert {"market-crash", "tech-bubble", "commodity-surge", "rate-cycle"}.issubset(set(samples))
    for name in samples:
        ds1 = get_sample_dataset(name)
        ds2 = get_sample_dataset(name)
        assert len(ds1.bars) >= 80
        assert len(ds1.events) >= 3
        assert len(ds1.regimes) >= 2
        assert ds1.bars[0] == ds2.bars[0]
        assert ds1.bars[-1] == ds2.bars[-1]
    with pytest.raises(KeyError):
        get_sample_dataset("unknown-sample")


def test_csv_and_events_roundtrip(tmp_path: Path) -> None:
    ds = get_sample_dataset("market-crash")
    csv_text = dataset_to_csv_text(ds)
    ev_text = events_to_csv_text(ds.events)

    csv_file = tmp_path / "prices.csv"
    ev_file = tmp_path / "events.csv"
    csv_file.write_text(csv_text, encoding="utf-8")
    ev_file.write_text(ev_text, encoding="utf-8")

    loaded_ev = load_events_csv(ev_file)
    loaded_ds = load_csv(csv_file, events=loaded_ev, title="Custom Test", symbol="TST")
    assert len(loaded_ds.bars) == len(ds.bars)
    assert len(loaded_ds.events) == len(ds.events)
    assert loaded_ds.bars[0].date == ds.bars[0].date
    assert loaded_ds.bars[-1].close == pytest.approx(ds.bars[-1].close, abs=0.02)


def test_load_csv_text_errors() -> None:
    with pytest.raises(ValueError):
        load_csv_text("")
    assert load_events_csv_text("") == []


def test_load_json_object_and_list(tmp_path: Path) -> None:
    obj_path = tmp_path / "data_obj.json"
    obj_path.write_text(
        json.dumps(
            {
                "title": "JSON Equity",
                "symbol": "JSN",
                "bars": [
                    {"date": "2025-01-01", "open": 100, "high": 105, "low": 98, "close": 103, "volume": 1000},
                    {"date": "2025-01-02", "open": 103, "high": 108, "low": 101, "close": 107, "volume": 1400},
                ],
                "events": [{"date": "2025-01-02", "label": "Breakout", "kind": "breakout"}],
            }
        ),
        encoding="utf-8",
    )
    ds = load_json(obj_path)
    assert ds.symbol == "JSN"
    assert len(ds.bars) == 2
    assert len(ds.events) == 1

    list_path = tmp_path / "data_list.json"
    list_path.write_text(
        json.dumps([{"date": "2025-01-01", "open": 50, "high": 55, "low": 48, "close": 52}]),
        encoding="utf-8",
    )
    ds2 = load_json(list_path)
    assert len(ds2.bars) == 1


@pytest.mark.parametrize(
    "theme_name",
    ["bloomberg-terminal", "ft-editorial", "tradingview-clean", "wsj-print"],
)
def test_render_frame_all_themes(theme_name: str) -> None:
    ds = get_sample_dataset("market-crash")
    cfg = ChartConfig(
        width=640,
        height=360,
        theme=theme_name,
        show_bollinger=True,
        supersample=1,
    )
    img = render_frame(ds, cfg, progress=1.0)
    assert img.size == (640, 360)
    assert img.mode == "RGB"


def test_render_frame_progress_and_interpolation() -> None:
    ds = get_sample_dataset("tech-bubble")
    renderer = CandleRenderer(ds, ChartConfig(width=640, height=360, supersample=1))
    f0 = renderer.render_frame(progress=0.0)
    f5 = renderer.render_frame(progress=0.5)
    f1 = renderer.render_frame(progress=1.0)
    assert f0.tobytes() != f5.tobytes()
    assert f5.tobytes() != f1.tobytes()


def test_render_frame_transparent_rgba() -> None:
    ds = get_sample_dataset("commodity-surge")
    cfg = ChartConfig(width=640, height=360, transparent=True, supersample=1)
    img = render_frame(ds, cfg, progress=0.8)
    assert img.mode == "RGBA"
    # Corner pixel outside chart panel should be transparent
    assert img.getpixel((0, 0))[3] == 0


def test_render_frame_minimal_flags_and_scrolling_window() -> None:
    ds = get_sample_dataset("rate-cycle")
    cfg = ChartConfig(
        width=640,
        height=360,
        show_volume=False,
        show_hud=False,
        show_events=False,
        show_regimes=False,
        visible_bars=40,
        watermark="proofgauge",
        supersample=1,
    )
    img = render_frame(ds, cfg, progress=0.75)
    assert img.size == (640, 360)


def test_export_png(tmp_path: Path) -> None:
    ds = get_sample_dataset("market-crash")
    out = tmp_path / "out.png"
    render_png(ds, ChartConfig(width=640, height=360, supersample=1), out, progress=0.9)
    assert out.is_file() and out.stat().st_size > 2000
    with Image.open(out) as im:
        assert im.size == (640, 360)


def test_export_gif(tmp_path: Path) -> None:
    ds = get_sample_dataset("market-crash")
    out = tmp_path / "out.gif"
    cfg = ChartConfig(width=480, height=270, fps=8, duration=1.5, supersample=1)
    render_gif(ds, cfg, out, hold_seconds=0.2)
    assert out.is_file() and out.stat().st_size > 4000
    with Image.open(out) as im:
        assert getattr(im, "is_animated", False) is True


def test_export_mp4(tmp_path: Path) -> None:
    ds = get_sample_dataset("tech-bubble")
    out = tmp_path / "out.mp4"
    cfg = ChartConfig(width=480, height=270, fps=12, duration=1.0, supersample=1)
    render_mp4(ds, cfg, out, hold_seconds=0.2)
    assert out.is_file() and out.stat().st_size > 4000


def test_export_transparent_webm(tmp_path: Path) -> None:
    ds = get_sample_dataset("commodity-surge")
    out = tmp_path / "out.webm"
    cfg = ChartConfig(width=480, height=270, fps=12, duration=1.0, transparent=True, supersample=1)
    render_webm(ds, cfg, out, hold_seconds=0.2)
    assert out.is_file() and out.stat().st_size > 4000


def test_render_proof_sheet(tmp_path: Path) -> None:
    out = tmp_path / "proof.png"
    render_proof_sheet(out)
    assert out.is_file() and out.stat().st_size > 50_000
    with Image.open(out) as im:
        assert im.width >= 2400
        assert im.height >= 1400


def test_cli_themes_and_samples(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_main(["themes"]) == 0
    out = capsys.readouterr().out
    assert "bloomberg-terminal" in out
    assert "ft-editorial" in out

    assert cli_main(["samples"]) == 0
    out2 = capsys.readouterr().out
    assert "market-crash" in out2
    assert "tech-bubble" in out2


def test_cli_render_png_and_invalid_format(tmp_path: Path) -> None:
    out = tmp_path / "cli_chart.png"
    rc = cli_main(
        [
            "render",
            "--sample",
            "market-crash",
            "--theme",
            "ft-editorial",
            "--bollinger",
            "--width",
            "640",
            "--height",
            "360",
            "--supersample",
            "1",
            "--output",
            str(out),
        ]
    )
    assert rc == 0
    assert out.is_file()

    bad = tmp_path / "bad.xyz"
    rc_bad = cli_main(["render", "--sample", "market-crash", "--output", str(bad)])
    assert rc_bad == 2


def test_studio_http_endpoints() -> None:
    server = create_studio_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/") as r:
            html = r.read().decode("utf-8")
            assert "CANDLERUN STUDIO" in html

        with urllib.request.urlopen(f"{base}/api/meta") as r:
            meta = json.loads(r.read().decode("utf-8"))
            assert len(meta["themes"]) == 4
            assert "market-crash" in meta["samples"]

        with urllib.request.urlopen(f"{base}/api/sample?name=tech-bubble") as r:
            sample = json.loads(r.read().decode("utf-8"))
            assert sample["symbol"] == "NDX"
            assert "date,open,high,low,close,volume" in sample["ohlcv_csv"]

        req = urllib.request.Request(
            f"{base}/api/preview",
            data=json.dumps({"sample": "market-crash", "theme": "wsj-print", "progress": 0.85}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as r:
            png_bytes = r.read()
            assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"

        req_exp = urllib.request.Request(
            f"{base}/api/export",
            data=json.dumps(
                {"sample": "rate-cycle", "theme": "tradingview-clean", "format": "png", "width": 480, "height": 270, "supersample": 1}
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_exp) as r:
            exp_bytes = r.read()
            assert exp_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        server.shutdown()
        server.server_close()


def test_event_pin_collision_avoidance_many_pins() -> None:
    ds = get_sample_dataset("market-crash")
    # Stress-test many nearby event pins to verify no crash and clean rendering
    ds.events = [
        EventPin(date=ds.bars[i].date, label=f"Shock Event {i}", kind="crash")
        for i in range(40, 56, 2)
    ]
    img = render_frame(ds, ChartConfig(width=960, height=540, supersample=1), progress=1.0)
    assert img.size == (960, 540)
