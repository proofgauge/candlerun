"""Command-line interface for candlerun."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .data import (
    get_sample_dataset,
    list_sample_datasets,
    load_csv,
    load_events_csv,
    load_json,
)
from .exporter import render_gif, render_mp4, render_png, render_proof_sheet, render_webm
from .models import ChartConfig
from .studio import run_studio
from .themes import list_themes


def _parse_int_list(raw: str) -> tuple[int, ...]:
    if not raw or raw.lower() in {"none", "off", "0"}:
        return ()
    return tuple(int(x.strip()) for x in raw.split(",") if x.strip())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="candlerun",
        description="Broadcast-grade animated financial candlestick, indicator, volume & event video renderer.",
    )
    parser.add_argument("--version", action="version", version=f"candlerun {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_render = sub.add_parser("render", help="Render OHLCV data to PNG, GIF, MP4, or WebM.")
    src = p_render.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", "-i", help="Path to OHLCV CSV or JSON file.")
    src.add_argument("--sample", "-s", choices=list_sample_datasets(), help="Built-in historical sample dataset.")
    p_render.add_argument("--events", "-e", help="Optional CSV file of event pins (date,label,kind[,subtitle]).")
    p_render.add_argument("--title", help="Override chart title.")
    p_render.add_argument("--symbol", help="Override ticker symbol.")
    p_render.add_argument("--currency", default="$", help="Currency prefix (default: $).")
    p_render.add_argument("--theme", "-t", default="bloomberg-terminal", help="Visual theme name.")
    p_render.add_argument("--output", "-o", required=True, help="Output file path (.png, .gif, .mp4, .webm).")
    p_render.add_argument("--format", "-f", choices=["png", "gif", "mp4", "webm"], help="Explicit output format.")
    p_render.add_argument("--width", type=int, default=1280, help="Frame width in pixels (default: 1280).")
    p_render.add_argument("--height", type=int, default=720, help="Frame height in pixels (default: 720).")
    p_render.add_argument("--fps", type=int, default=24, help="Frames per second for animations (default: 24).")
    p_render.add_argument("--duration", type=float, default=6.0, help="Animation duration in seconds (default: 6.0).")
    p_render.add_argument("--sma", default="20", help="Comma-separated SMA periods or 'none' (default: 20).")
    p_render.add_argument("--ema", default="50", help="Comma-separated EMA periods or 'none' (default: 50).")
    p_render.add_argument("--bollinger", action="store_true", help="Enable Bollinger Bands overlay.")
    p_render.add_argument("--no-volume", action="store_true", help="Hide bottom volume histogram.")
    p_render.add_argument("--no-hud", action="store_true", help="Hide top OHLCV HUD header.")
    p_render.add_argument("--no-events", action="store_true", help="Hide event callout pins.")
    p_render.add_argument("--no-regimes", action="store_true", help="Hide shaded regime zones.")
    p_render.add_argument("--transparent", action="store_true", help="Transparent alpha background (PNG/WebM).")
    p_render.add_argument("--supersample", type=int, default=2, choices=[1, 2, 3], help="Supersampling factor.")
    p_render.add_argument("--progress", type=float, default=1.0, help="Playback progress [0.0..1.0] for PNG.")

    sub.add_parser("themes", help="List available chart themes.")
    sub.add_parser("samples", help="List built-in historical sample datasets.")

    p_proof = sub.add_parser("proof-sheet", help="Render the 4-theme showcase proof sheet.")
    p_proof.add_argument("--output", "-o", default="docs/proof-sheet.png", help="Output PNG path.")

    p_studio = sub.add_parser("studio", help="Launch local candlerun studio web UI.")
    p_studio.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    p_studio.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765).")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, OverflowError) as exc:
        print(f"candlerun: {exc}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    if args.command == "themes":
        for t in list_themes():
            mode = "dark" if t.is_dark else "light"
            print(f"{t.name:20s} [{mode:5s}]  {t.display_name} — {t.description}")
        return 0

    if args.command == "samples":
        for name in list_sample_datasets():
            ds = get_sample_dataset(name)
            print(f"{name:18s} {ds.symbol:6s} ({len(ds.bars)} bars, {len(ds.events)} events) — {ds.title}")
        return 0

    if args.command == "proof-sheet":
        out = render_proof_sheet(args.output)
        print(f"Wrote proof sheet: {out}")
        return 0

    if args.command == "studio":
        run_studio(host=args.host, port=args.port)
        return 0

    if args.command == "render":
        if args.sample:
            ds = get_sample_dataset(args.sample)
        else:
            in_path = Path(args.input)
            if in_path.suffix.lower() == ".json":
                ds = load_json(in_path)
            else:
                ds = load_csv(in_path, currency=args.currency)

        if args.events:
            ds.events = load_events_csv(args.events)
        if args.title:
            ds.title = args.title
        if args.symbol:
            ds.symbol = args.symbol

        out_path = Path(args.output)
        fmt = (args.format or out_path.suffix.lstrip(".")).lower()
        if fmt not in {"png", "gif", "mp4", "webm"}:
            print(f"Error: unsupported output format '{fmt}'. Use png, gif, mp4, or webm.", file=sys.stderr)
            return 2

        cfg = ChartConfig(
            width=args.width,
            height=args.height,
            fps=args.fps,
            duration=args.duration,
            theme=args.theme,
            sma_periods=_parse_int_list(args.sma),
            ema_periods=_parse_int_list(args.ema),
            show_bollinger=args.bollinger,
            show_volume=not args.no_volume,
            show_hud=not args.no_hud,
            show_events=not args.no_events,
            show_regimes=not args.no_regimes,
            transparent=args.transparent,
            supersample=args.supersample,
        )

        if fmt == "png":
            render_png(ds, cfg, out_path, progress=args.progress)
        elif fmt == "gif":
            render_gif(ds, cfg, out_path)
        elif fmt == "mp4":
            render_mp4(ds, cfg, out_path)
        elif fmt == "webm":
            render_webm(ds, cfg, out_path)

        print(f"Rendered {fmt.upper()}: {out_path}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
