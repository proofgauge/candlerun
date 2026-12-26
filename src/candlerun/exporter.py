"""PNG, animated GIF, MP4, transparent WebM, and proof-sheet exporters."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw

from candlerun._output import gif_delays, staged_output

from .data import get_sample_dataset
from .fonts import load_font
from .models import ChartConfig, Dataset
from .renderer import CandleRenderer
from .themes import get_theme


def _frame_progresses(total_frames: int, hold_frames: int = 0) -> Iterator[float]:
    anim_frames = max(2, total_frames - hold_frames)
    for i in range(anim_frames):
        yield i / (anim_frames - 1)
    for _ in range(hold_frames):
        yield 1.0


def render_png(
    dataset: Dataset,
    config: ChartConfig,
    output_path: str | Path,
    progress: float = 1.0,
) -> Path:
    """Render a single high-resolution PNG frame."""
    final = Path(output_path)
    with staged_output(final) as out:
        renderer = CandleRenderer(dataset, config)
        img = renderer.render_frame(progress=progress)
        img.save(out, format="PNG", optimize=True)
        return final


def render_gif(
    dataset: Dataset,
    config: ChartConfig,
    output_path: str | Path,
    hold_seconds: float = 1.0,
) -> Path:
    """Render an animated GIF with crisp palette quantization."""
    final = Path(output_path)
    with staged_output(final) as out:
        fps = max(5, min(30, int(config.fps)))
        hold_frames = max(0, int(round(hold_seconds * fps)))
        total_frames = max(12, int(round(config.duration * fps))) + hold_frames
        renderer = CandleRenderer(dataset, replace(config, transparent=False))

        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            with tempfile.TemporaryDirectory(prefix="candlerun_gif_") as tmp:
                tmp_dir = Path(tmp)
                raw_mp4 = tmp_dir / "raw.mp4"
                palette = tmp_dir / "palette.png"
                cmd_raw = [
                    ffmpeg,
                    "-y",
                    "-f",
                    "rawvideo",
                    "-vcodec",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    f"{config.width}x{config.height}",
                    "-r",
                    str(fps),
                    "-i",
                    "-",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-crf",
                    "12",
                    "-pix_fmt",
                    "yuv420p",
                    str(raw_mp4),
                ]
                proc = subprocess.Popen(
                    cmd_raw,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                assert proc.stdin is not None
                try:
                    for p in _frame_progresses(total_frames, hold_frames):
                        frame = renderer.render_frame(progress=p).convert("RGB")
                        proc.stdin.write(frame.tobytes())
                finally:
                    proc.stdin.close()
                stderr_raw = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
                if proc.wait() != 0:
                    raise RuntimeError(f"FFmpeg raw encode failed: {stderr_raw}")

                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-i",
                        str(raw_mp4),
                        "-vf",
                        "palettegen=max_colors=256:stats_mode=diff",
                        str(palette),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-i",
                        str(raw_mp4),
                        "-i",
                        str(palette),
                        "-lavfi",
                        "paletteuse=dither=sierra2_4a:diff_mode=rectangle",
                        "-loop",
                        "0",
                        str(out),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                return final

        # Pillow fallback if ffmpeg is unavailable
        frames = [
            renderer.render_frame(progress=p).convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
            for p in _frame_progresses(total_frames, hold_frames)
        ]
        frames[0].save(
            out,
            save_all=True,
            append_images=frames[1:],
            duration=gif_delays(len(frames), fps),
            loop=0,
            optimize=True,
        )
        return final


def render_mp4(
    dataset: Dataset,
    config: ChartConfig,
    output_path: str | Path,
    hold_seconds: float = 1.0,
) -> Path:
    """Render an H.264 MP4 video via FFmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for MP4 export but was not found on PATH.")
    final = Path(output_path)
    with staged_output(final) as out:
        fps = max(10, min(60, int(config.fps)))
        hold_frames = max(0, int(round(hold_seconds * fps)))
        total_frames = max(12, int(round(config.duration * fps))) + hold_frames

        w = config.width - (config.width % 2)
        h = config.height - (config.height % 2)
        cfg = replace(config, width=w, height=h, transparent=False)
        renderer = CandleRenderer(dataset, cfg)

        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out),
        ]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None
        try:
            for p in _frame_progresses(total_frames, hold_frames):
                frame = renderer.render_frame(progress=p).convert("RGB")
                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        if proc.wait() != 0:
            raise RuntimeError(f"FFmpeg MP4 export failed: {stderr_out}")
        return final


def render_webm(
    dataset: Dataset,
    config: ChartConfig,
    output_path: str | Path,
    hold_seconds: float = 1.0,
) -> Path:
    """Render a VP9 WebM video (supports transparent alpha when config.transparent=True)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for WebM export but was not found on PATH.")
    final = Path(output_path)
    with staged_output(final) as out:
        fps = max(10, min(60, int(config.fps)))
        hold_frames = max(0, int(round(hold_seconds * fps)))
        total_frames = max(12, int(round(config.duration * fps))) + hold_frames

        w = config.width - (config.width % 2)
        h = config.height - (config.height % 2)
        cfg = replace(config, width=w, height=h)
        renderer = CandleRenderer(dataset, cfg)

        in_pix = "rgba" if cfg.transparent else "rgb24"
        out_pix = "yuva420p" if cfg.transparent else "yuv420p"

        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            in_pix,
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libvpx-vp9",
            "-b:v",
            "0",
            "-crf",
            "24",
            "-auto-alt-ref",
            "0",
            "-pix_fmt",
            out_pix,
            str(out),
        ]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None
        try:
            for p in _frame_progresses(total_frames, hold_frames):
                frame = renderer.render_frame(progress=p)
                frame = frame.convert("RGBA") if cfg.transparent else frame.convert("RGB")
                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        if proc.wait() != 0:
            raise RuntimeError(f"FFmpeg WebM export failed: {stderr_out}")
        return final


def render_proof_sheet(output_path: str | Path) -> Path:
    """Render a high-resolution 2x2 showcase proof sheet across all 4 built-in themes."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    panel_w, panel_h = 1200, 675
    gap = 32
    margin_x = 40
    header_h = 112
    footer_h = 38
    label_h = 34

    canvas_w = margin_x * 2 + panel_w * 2 + gap
    canvas_h = header_h + (panel_h + label_h) * 2 + gap + footer_h

    sheet = Image.new("RGB", (canvas_w, canvas_h), (8, 11, 17))
    draw = ImageDraw.Draw(sheet)

    title_font = load_font("sans_bold", 34)
    sub_font = load_font("mono_regular", 15)
    badge_font = load_font("mono_bold", 13)
    panel_label_font = load_font("mono_bold", 14)

    draw.text((margin_x, 26), "CANDLERUN  v1.0.0", font=title_font, fill=(244, 247, 252))
    draw.text(
        (margin_x, 70),
        "BROADCAST-GRADE ANIMATED FINANCIAL CANDLESTICK, INDICATOR, VOLUME & EVENT-ANNOTATION RENDERER",
        font=sub_font,
        fill=(146, 162, 188),
    )

    spec = "CPU-ONLY  ·  2X SUPERSAMPLED  ·  PNG / GIF / MP4 / VP9 ALPHA WEBM"
    sb = draw.textbbox((0, 0), spec, font=badge_font)
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]
    sx0 = canvas_w - margin_x - sw - 26
    sy0 = 34
    draw.rounded_rectangle(
        [sx0, sy0, canvas_w - margin_x, sy0 + sh + 16],
        radius=6,
        fill=(18, 26, 40),
        outline=(52, 70, 98),
        width=1,
    )
    draw.text((sx0 + 13, sy0 + 8 - sb[1]), spec, font=badge_font, fill=(255, 166, 36))

    draw.line([(margin_x, header_h - 14), (canvas_w - margin_x, header_h - 14)], fill=(30, 42, 62), width=1)

    panels = [
        ("bloomberg-terminal", "market-crash", (20,), (50,), True, 1.0),
        ("ft-editorial", "tech-bubble", (20,), (50,), False, 1.0),
        ("tradingview-clean", "commodity-surge", (15,), (40,), True, 1.0),
        ("wsj-print", "rate-cycle", (20,), (50,), False, 1.0),
    ]

    for idx, (theme_name, sample_name, smas, emas, show_bb, prog) in enumerate(panels):
        row = idx // 2
        col = idx % 2
        x = margin_x + col * (panel_w + gap)
        y = header_h + row * (panel_h + label_h + gap)

        theme = get_theme(theme_name)
        ds = get_sample_dataset(sample_name)
        cfg = ChartConfig(
            width=panel_w,
            height=panel_h,
            theme=theme_name,
            sma_periods=smas,
            ema_periods=emas,
            show_bollinger=show_bb,
            show_volume=True,
            show_hud=True,
            show_events=True,
            show_regimes=True,
            supersample=2,
        )
        panel_img = CandleRenderer(ds, cfg).render_frame(progress=prog).convert("RGB")

        tag = f"0{idx + 1}  {theme.display_name.upper()}  ({theme_name})  ·  SAMPLE: {sample_name}"
        if show_bb:
            tag += "  ·  BOLLINGER BANDS ON"
        draw.text((x + 2, y + 6), tag, font=panel_label_font, fill=(192, 206, 226))

        py = y + label_h
        draw.rectangle(
            [x - 1, py - 1, x + panel_w + 1, py + panel_h + 1],
            outline=(48, 64, 88),
            width=1,
        )
        sheet.paste(panel_img, (x, py))

    footer_font = load_font("mono_regular", 12)
    draw.text(
        (margin_x, canvas_h - 26),
        "proofgauge/candlerun  ·  MIT License  ·  github.com/proofgauge/candlerun",
        font=footer_font,
        fill=(108, 124, 150),
    )

    sheet.save(out, format="PNG", optimize=True)
    return out
