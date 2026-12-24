"""Studio-grade 2x supersampled financial candlestick renderer."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PIL import Image, ImageDraw

from .fonts import load_font
from .indicators import (
    compute_bollinger,
    compute_ema,
    compute_sma,
    format_price,
    format_volume,
    nice_ticks,
)
from .models import Bar, ChartConfig, Dataset, EventPin, RegimeZone
from .themes import RGB, RGBA, Theme, get_theme


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _blend_alpha(color: RGB, alpha: int) -> RGBA:
    return (color[0], color[1], color[2], max(0, min(255, alpha)))


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    color: RGBA,
    width: int = 1,
    dash: int = 8,
    gap: int = 6,
) -> None:
    dx = x1 - x0
    dy = y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(dist, pos + dash)
        draw.line(
            [(x0 + ux * pos, y0 + uy * pos), (x0 + ux * end, y0 + uy * end)],
            fill=color,
            width=width,
        )
        pos += dash + gap


@dataclass
class _PrecomputedSeries:
    closes: list[float]
    smas: dict[int, list[float | None]]
    emas: dict[int, list[float | None]]
    bb_upper: list[float | None] | None
    bb_mid: list[float | None] | None
    bb_lower: list[float | None] | None
    date_to_idx: dict[str, int]
    indexed_events: list[tuple[int, EventPin]]
    indexed_regimes: list[tuple[int, int, RegimeZone]]


class CandleRenderer:
    """High-precision CPU candlestick chart renderer with dynamic Y-axis auto-framing."""

    def __init__(self, dataset: Dataset, config: ChartConfig | None = None) -> None:
        self.dataset = dataset
        self.config = config or ChartConfig()
        self.theme: Theme = get_theme(self.config.theme)
        self.series = self._precompute()

    def _precompute(self) -> _PrecomputedSeries:
        bars = self.dataset.bars
        closes = [b.close for b in bars]
        smas = {p: compute_sma(closes, p) for p in self.config.sma_periods if p > 1}
        emas = {p: compute_ema(closes, p) for p in self.config.ema_periods if p > 1}
        bb_u = bb_m = bb_l = None
        if self.config.show_bollinger:
            bb_u, bb_m, bb_l = compute_bollinger(
                closes,
                period=self.config.bollinger_period,
                num_std=self.config.bollinger_std,
            )

        date_to_idx = {b.date: i for i, b in enumerate(bars)}

        def _nearest_idx(target_date: str) -> int | None:
            if target_date in date_to_idx:
                return date_to_idx[target_date]
            for i, b in enumerate(bars):
                if b.date >= target_date:
                    return i
            return len(bars) - 1 if bars else None

        indexed_events: list[tuple[int, EventPin]] = []
        for ev in self.dataset.events:
            idx = _nearest_idx(ev.date)
            if idx is not None:
                indexed_events.append((idx, ev))
        indexed_events.sort(key=lambda pair: pair[0])

        indexed_regimes: list[tuple[int, int, RegimeZone]] = []
        for reg in self.dataset.regimes:
            s_idx = _nearest_idx(reg.start_date)
            e_idx = _nearest_idx(reg.end_date)
            if s_idx is not None and e_idx is not None and e_idx >= s_idx:
                indexed_regimes.append((s_idx, e_idx, reg))

        return _PrecomputedSeries(
            closes=closes,
            smas=smas,
            emas=emas,
            bb_upper=bb_u,
            bb_mid=bb_m,
            bb_lower=bb_l,
            date_to_idx=date_to_idx,
            indexed_events=indexed_events,
            indexed_regimes=indexed_regimes,
        )

    def _compute_y_bounds(self, start_idx: int, end_idx: int, frac: float) -> tuple[float, float]:
        """Compute smoothly interpolated Y-axis min/max over the visible window."""
        bars = self.dataset.bars

        def _window_range(hi_idx: int) -> tuple[float, float]:
            hi_idx = max(start_idx, min(len(bars) - 1, hi_idx))
            lo_vals: list[float] = []
            hi_vals: list[float] = []
            for i in range(start_idx, hi_idx + 1):
                b = bars[i]
                lo_vals.append(b.low)
                hi_vals.append(b.high)
                if self.series.bb_upper is not None and self.series.bb_upper[i] is not None:
                    hi_vals.append(self.series.bb_upper[i])  # type: ignore[arg-type]
                if self.series.bb_lower is not None and self.series.bb_lower[i] is not None:
                    lo_vals.append(self.series.bb_lower[i])  # type: ignore[arg-type]
            vmin = min(lo_vals)
            vmax = max(hi_vals)
            span = max(vmax - vmin, max(abs(vmax) * 0.02, 1e-3))
            return vmin - span * 0.12, vmax + span * 0.22

        lo0, hi0 = _window_range(end_idx)
        if end_idx + 1 < len(bars) and frac > 0.0:
            lo1, hi1 = _window_range(end_idx + 1)
            t = _ease_out_cubic(frac)
            return lo0 + (lo1 - lo0) * t, hi0 + (hi1 - hi0) * t
        return lo0, hi0

    def render_frame(self, progress: float = 1.0) -> Image.Image:
        """Render a single frame at playback progress in [0.0, 1.0]."""
        cfg = self.config
        theme = self.theme
        bars = self.dataset.bars
        n_bars = len(bars)

        progress = max(0.0, min(1.0, float(progress)))
        intro = max(1, min(cfg.intro_bars, n_bars))
        float_count = intro + (n_bars - intro) * progress
        last_full_idx = min(n_bars - 1, max(0, int(math.floor(float_count)) - 1))
        next_idx = min(n_bars - 1, last_full_idx + 1)
        frac = float_count - math.floor(float_count)
        if last_full_idx >= n_bars - 1:
            frac = 0.0

        if cfg.visible_bars and cfg.visible_bars > 0:
            win_size = min(n_bars, cfg.visible_bars)
            end_idx = last_full_idx + (1 if frac > 0.02 and next_idx > last_full_idx else 0)
            start_idx = max(0, end_idx - win_size + 1)
            slot_count = max(win_size, 12)
        else:
            start_idx = 0
            end_idx = last_full_idx + (1 if frac > 0.02 and next_idx > last_full_idx else 0)
            slot_count = max(n_bars, 12)

        ss = max(1, min(3, int(cfg.supersample)))
        W = cfg.width * ss
        H = cfg.height * ss

        def sc(v: float) -> int:
            return int(round(v * ss))

        if cfg.transparent:
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        else:
            img = Image.new("RGBA", (W, H), (*theme.bg, 255))

        def _new_layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            return layer, ImageDraw.Draw(layer, "RGBA")

        # Layout metrics
        pad_x = sc(30)
        pad_top = sc(18)
        right_axis_w = sc(96)
        date_axis_h = sc(30)
        progress_h = sc(4)

        hud_h = sc(92) if cfg.show_hud else 0
        chart_left = pad_x
        chart_right = W - right_axis_w - sc(12)
        chart_w = max(sc(200), chart_right - chart_left)
        chart_top = pad_top + hud_h + (sc(12) if cfg.show_hud else sc(4))
        chart_bottom_all = H - date_axis_h - progress_h - sc(12)

        if cfg.show_volume:
            vol_h = int((chart_bottom_all - chart_top) * 0.21)
            vol_gap = sc(10)
            price_top = chart_top
            price_bottom = chart_bottom_all - vol_h - vol_gap
            vol_top = price_bottom + vol_gap
            vol_bottom = chart_bottom_all
        else:
            price_top = chart_top
            price_bottom = chart_bottom_all
            vol_top = vol_bottom = chart_bottom_all

        price_h = max(sc(100), price_bottom - price_top)

        # Base panel layer
        panel_layer, pdraw = _new_layer()
        panel_alpha = 218 if cfg.transparent else 255
        pdraw.rounded_rectangle(
            [chart_left, price_top, chart_right, price_bottom],
            radius=sc(6),
            fill=(*theme.panel_bg, panel_alpha),
            outline=(*theme.panel_border, 255),
            width=max(1, sc(1)),
        )
        if cfg.show_volume:
            pdraw.rounded_rectangle(
                [chart_left, vol_top, chart_right, vol_bottom],
                radius=sc(5),
                fill=(*theme.panel_bg, panel_alpha),
                outline=(*theme.panel_border, 255),
                width=max(1, sc(1)),
            )
        img = Image.alpha_composite(img, panel_layer)

        # Dynamic Y-axis bounds
        y_min, y_max = self._compute_y_bounds(start_idx, last_full_idx, frac)

        def price_to_y(p: float) -> float:
            ratio = (p - y_min) / max(1e-9, (y_max - y_min))
            return price_bottom - ratio * price_h

        inner_pad_l = sc(14)
        inner_pad_r = sc(16)
        plot_w = max(sc(100), chart_w - inner_pad_l - inner_pad_r)
        step_x = plot_w / max(1, slot_count)

        def idx_to_x(idx: int) -> float:
            return chart_left + inner_pad_l + (idx - start_idx + 0.5) * step_x

        # 1. Shaded Regime Zones (true alpha-composited translucent washes)
        if cfg.show_regimes and self.series.indexed_regimes:
            reg_layer, rdraw = _new_layer()
            regime_font = load_font(theme.mono_bold_font, sc(10))
            for s_idx, e_idx, reg in self.series.indexed_regimes:
                if s_idx > end_idx or e_idx < start_idx:
                    continue
                vis_s = max(start_idx, s_idx)
                vis_e = min(end_idx, e_idx)
                rx0 = max(chart_left + sc(2), idx_to_x(vis_s) - step_x * 0.48)
                rx1 = min(chart_right - sc(2), idx_to_x(vis_e) + step_x * 0.48)
                if rx1 <= rx0 + sc(2):
                    continue
                rfill = theme.regime_fill(reg.kind)
                rdraw.rectangle([rx0, price_top + sc(1), rx1, price_bottom - sc(1)], fill=rfill)
                accent_c = theme.pin_color("breakout" if reg.kind == "rally" else reg.kind)
                rdraw.rectangle([rx0, price_top + sc(1), rx1, price_top + sc(3)], fill=(*accent_c, 190))
                if rx1 - rx0 >= sc(68):
                    label_text = reg.label.upper()
                    bbox = rdraw.textbbox((0, 0), label_text, font=regime_font)
                    tw = bbox[2] - bbox[0]
                    th = bbox[3] - bbox[1]
                    if tw + sc(14) <= (rx1 - rx0):
                        px = rx0 + sc(7)
                        py = price_top + sc(8)
                        rdraw.rounded_rectangle(
                            [px - sc(4), py - sc(2), px + tw + sc(5), py + th + sc(4)],
                            radius=sc(3),
                            fill=(*theme.panel_bg, 220),
                            outline=(*accent_c, 150),
                            width=max(1, sc(1)),
                        )
                        rdraw.text((px, py - bbox[1]), label_text, font=regime_font, fill=(*accent_c, 240))
            img = Image.alpha_composite(img, reg_layer)

        # 2. Grid & Axis Labels Layer
        grid_layer, gdraw = _new_layer()
        axis_font = load_font(theme.mono_font, sc(11.5))
        ticks = nice_ticks(y_min, y_max, count=6)
        for tv in ticks:
            ty = price_to_y(tv)
            if ty < price_top + sc(10) or ty > price_bottom - sc(8):
                continue
            gdraw.line(
                [(chart_left + sc(1), ty), (chart_right - sc(1), ty)],
                fill=(*theme.grid, 200),
                width=max(1, sc(1)),
            )
            label = format_price(tv, self.dataset.currency)
            bbox = gdraw.textbbox((0, 0), label, font=axis_font)
            th = bbox[3] - bbox[1]
            gdraw.text(
                (chart_right + sc(10), ty - th / 2 - bbox[1]),
                label,
                font=axis_font,
                fill=(*theme.text_muted, 255),
            )

        desired_x_ticks = max(4, min(7, cfg.width // 180))
        tick_stride = max(1, slot_count // desired_x_ticks)
        last_label_right = -1e9
        for idx in range(start_idx, start_idx + slot_count, tick_stride):
            if idx >= n_bars:
                break
            tx = idx_to_x(idx)
            if tx < chart_left + sc(12) or tx > chart_right - sc(12):
                continue
            gdraw.line(
                [(tx, price_top + sc(1)), (tx, price_bottom - sc(1))],
                fill=(*theme.grid, 125),
                width=max(1, sc(1)),
            )
            if cfg.show_volume:
                gdraw.line(
                    [(tx, vol_top + sc(1)), (tx, vol_bottom - sc(1))],
                    fill=(*theme.grid, 110),
                    width=max(1, sc(1)),
                )
            d_label = bars[idx].date
            bbox = gdraw.textbbox((0, 0), d_label, font=axis_font)
            tw = bbox[2] - bbox[0]
            lx = tx - tw / 2
            if lx > last_label_right + sc(16) and lx + tw < chart_right + sc(20):
                gdraw.text(
                    (lx, chart_bottom_all + sc(7) - bbox[1]),
                    d_label,
                    font=axis_font,
                    fill=(*theme.text_muted, 255),
                )
                last_label_right = lx + tw
        img = Image.alpha_composite(img, grid_layer)

        # Build active leading bar
        active_bar = bars[last_full_idx]
        interpolated_next: Bar | None = None
        if frac > 0.02 and next_idx > last_full_idx:
            nb = bars[next_idx]
            e = _ease_out_cubic(frac)
            cur_close = nb.open + (nb.close - nb.open) * e
            cur_high = max(nb.open, cur_close) + (nb.high - max(nb.open, nb.close)) * e
            cur_low = min(nb.open, cur_close) - (min(nb.open, nb.close) - nb.low) * e
            interpolated_next = Bar(
                date=nb.date,
                open=nb.open,
                high=cur_high,
                low=cur_low,
                close=cur_close,
                volume=nb.volume * e,
            )
            active_bar = interpolated_next

        # 3. Bollinger Bands (true alpha-composited translucent channel)
        if (
            cfg.show_bollinger
            and self.series.bb_upper is not None
            and self.series.bb_lower is not None
        ):
            upper_pts: list[tuple[float, float]] = []
            lower_pts: list[tuple[float, float]] = []
            for i in range(start_idx, last_full_idx + 1):
                u_val = self.series.bb_upper[i]
                l_val = self.series.bb_lower[i]
                if u_val is not None and l_val is not None:
                    px = idx_to_x(i)
                    upper_pts.append((px, price_to_y(u_val)))
                    lower_pts.append((px, price_to_y(l_val)))
            if len(upper_pts) >= 2:
                bb_layer, bdraw = _new_layer()
                poly = upper_pts + list(reversed(lower_pts))
                bdraw.polygon(poly, fill=theme.bb_fill)
                bdraw.line(upper_pts, fill=(*theme.bb_line, 175), width=max(1, sc(1.3)))
                bdraw.line(lower_pts, fill=(*theme.bb_line, 175), width=max(1, sc(1.3)))
                img = Image.alpha_composite(img, bb_layer)

        # 4. Volume Histogram (translucent composited bars)
        if cfg.show_volume:
            vol_layer, vdraw = _new_layer()
            max_vol = max((bars[i].volume for i in range(start_idx, end_idx + 1)), default=1.0)
            max_vol = max(max_vol, 1.0)
            vol_h_inner = max(sc(10), (vol_bottom - vol_top) - sc(12))
            vol_bar_w = max(sc(2), step_x * 0.62)

            for i in range(start_idx, last_full_idx + 1):
                b = bars[i]
                bx = idx_to_x(i)
                bh = (b.volume / max_vol) * vol_h_inner
                vcol = theme.up_volume if b.is_up else theme.down_volume
                vdraw.rectangle(
                    [bx - vol_bar_w / 2, vol_bottom - sc(2) - bh, bx + vol_bar_w / 2, vol_bottom - sc(2)],
                    fill=vcol,
                )
            if interpolated_next is not None:
                bx = idx_to_x(next_idx)
                bh = (interpolated_next.volume / max_vol) * vol_h_inner
                vcol = theme.up_volume if interpolated_next.is_up else theme.down_volume
                vdraw.rectangle(
                    [bx - vol_bar_w / 2, vol_bottom - sc(2) - bh, bx + vol_bar_w / 2, vol_bottom - sc(2)],
                    fill=vcol,
                )

            vol_label_font = load_font(theme.mono_font, sc(10))
            vdraw.text(
                (chart_left + sc(8), vol_top + sc(4)),
                "VOLUME",
                font=vol_label_font,
                fill=(*theme.text_muted, 210),
            )
            peak_vol_str = format_volume(max_vol)
            vdraw.text(
                (chart_right + sc(10), vol_top + sc(6)),
                peak_vol_str,
                font=vol_label_font,
                fill=(*theme.text_muted, 210),
            )
            img = Image.alpha_composite(img, vol_layer)

        # 5. Candlesticks & Moving Averages Layer
        chart_layer, cdraw = _new_layer()
        candle_w = max(sc(2.2), min(sc(18), step_x * 0.64))
        wick_w = max(1, sc(1.4))

        def _draw_candle(idx: int, b: Bar) -> None:
            cx = idx_to_x(idx)
            y_hi = price_to_y(b.high)
            y_lo = price_to_y(b.low)
            y_op = price_to_y(b.open)
            y_cl = price_to_y(b.close)
            body_top = min(y_op, y_cl)
            body_bot = max(y_op, y_cl)
            if body_bot - body_top < max(1.0, sc(1.2)):
                body_bot = body_top + max(1.0, sc(1.2))

            wick_col = theme.up_wick if b.is_up else theme.down_wick
            body_col = theme.up_body if b.is_up else theme.down_body

            cdraw.line([(cx, y_hi), (cx, body_top)], fill=(*wick_col, 255), width=wick_w)
            cdraw.line([(cx, body_bot), (cx, y_lo)], fill=(*wick_col, 255), width=wick_w)

            x0 = cx - candle_w / 2
            x1 = cx + candle_w / 2
            if b.is_up and theme.hollow_up:
                cdraw.rectangle(
                    [x0, body_top, x1, body_bot],
                    fill=(*theme.panel_bg, 255),
                    outline=(*body_col, 255),
                    width=max(1, sc(1.4)),
                )
            else:
                cdraw.rectangle([x0, body_top, x1, body_bot], fill=(*body_col, 255))

        for i in range(start_idx, last_full_idx + 1):
            _draw_candle(i, bars[i])
        if interpolated_next is not None:
            _draw_candle(next_idx, interpolated_next)

        line_w = max(2, sc(2.0))
        for k_idx, (_period, values) in enumerate(self.series.smas.items()):
            col = theme.sma_colors[k_idx % len(theme.sma_colors)]
            pts = [
                (idx_to_x(i), price_to_y(values[i]))  # type: ignore[arg-type]
                for i in range(start_idx, last_full_idx + 1)
                if values[i] is not None
            ]
            if len(pts) >= 2:
                cdraw.line(pts, fill=(*col, 235), width=line_w, joint="curve")

        for k_idx, (_period, values) in enumerate(self.series.emas.items()):
            col = theme.ema_colors[k_idx % len(theme.ema_colors)]
            pts = [
                (idx_to_x(i), price_to_y(values[i]))  # type: ignore[arg-type]
                for i in range(start_idx, last_full_idx + 1)
                if values[i] is not None
            ]
            if len(pts) >= 2:
                cdraw.line(pts, fill=(*col, 235), width=line_w, joint="curve")

        # Live Current Price Horizontal Line & Right-Axis Pill
        live_y = price_to_y(active_bar.close)
        live_col = theme.up_body if active_bar.is_up else theme.down_body
        if price_top + sc(4) <= live_y <= price_bottom - sc(4):
            _draw_dashed_line(
                cdraw,
                chart_left + sc(2),
                live_y,
                chart_right,
                live_y,
                color=_blend_alpha(live_col, 165),
                width=max(1, sc(1.2)),
                dash=sc(5),
                gap=sc(4),
            )
            tag_font = load_font(theme.mono_bold_font, sc(11.5))
            tag_text = format_price(active_bar.close, self.dataset.currency)
            tb = cdraw.textbbox((0, 0), tag_text, font=tag_font)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            tag_x0 = chart_right + sc(4)
            tag_y0 = live_y - th / 2 - sc(5)
            tag_x1 = min(W - sc(4), tag_x0 + tw + sc(14))
            tag_y1 = live_y + th / 2 + sc(5)
            cdraw.rounded_rectangle(
                [tag_x0, tag_y0, tag_x1, tag_y1],
                radius=sc(4),
                fill=(*live_col, 255),
            )
            cdraw.text(
                (tag_x0 + sc(7), tag_y0 + (tag_y1 - tag_y0 - th) / 2 - tb[1]),
                tag_text,
                font=tag_font,
                fill=(255, 255, 255, 255),
            )
        img = Image.alpha_composite(img, chart_layer)

        # 6. Animated Collision-Free Event Callout Pins (composited cleanly)
        if cfg.show_events and self.series.indexed_events:
            pin_layer, edraw = _new_layer()
            pin_font = load_font(theme.label_font, sc(11.5))
            placed_rects: list[tuple[float, float, float, float]] = []

            def _overlaps(cand: tuple[float, float, float, float]) -> bool:
                cx0, cy0, cx1, cy1 = cand
                mx, my = sc(8), sc(6)
                for px0, py0, px1, py1 in placed_rects:
                    if not (cx1 + mx < px0 or cx0 - mx > px1 or cy1 + my < py0 or cy0 - my > py1):
                        return True
                return False

            for ev_idx, ev in self.series.indexed_events:
                if ev_idx < start_idx or ev_idx > end_idx:
                    continue
                age = float_count - (ev_idx + 1)
                if age < -0.5:
                    continue
                anim = _ease_out_cubic(max(0.0, min(1.0, (age + 0.5) / 3.5)))
                alpha_scale = anim
                slide_y = (1.0 - anim) * sc(10)

                bar = bars[ev_idx]
                px = idx_to_x(ev_idx)
                hi_y = price_to_y(bar.high)
                lo_y = price_to_y(bar.low)
                pcol = theme.pin_color(ev.kind)

                tb = edraw.textbbox((0, 0), ev.label, font=pin_font)
                tw, th = tb[2] - tb[0], tb[3] - tb[1]
                bw = tw + sc(22)
                bh = th + sc(12)

                bx0 = max(chart_left + sc(10), min(chart_right - bw - sc(10), px - bw / 2))
                bx1 = bx0 + bw

                prefer_above = (hi_y - price_top) > sc(76)
                min_by = price_top + sc(30)
                max_by = price_bottom - bh - sc(10)

                if prefer_above:
                    candidate_ys = [
                        hi_y - bh - sc(30) - k * (bh + sc(8)) for k in range(5)
                    ] + [lo_y + sc(28) + k * (bh + sc(8)) for k in range(4)]
                else:
                    candidate_ys = [
                        lo_y + sc(28) + k * (bh + sc(8)) for k in range(5)
                    ] + [hi_y - bh - sc(30) - k * (bh + sc(8)) for k in range(4)]

                chosen_by: float | None = None
                for cy in candidate_ys:
                    clamped = max(min_by, min(max_by, cy))
                    rect = (bx0, clamped, bx1, clamped + bh)
                    if not _overlaps(rect):
                        chosen_by = clamped
                        break
                if chosen_by is None:
                    chosen_by = max(min_by, min(max_by, candidate_ys[0]))

                by0 = chosen_by + slide_y
                by1 = by0 + bh
                placed_rects.append((bx0, chosen_by, bx1, chosen_by + bh))

                is_above = (by0 + by1) / 2 < (hi_y + lo_y) / 2
                anchor_y = hi_y - sc(4) if is_above else lo_y + sc(4)
                badge_edge_y = by1 if is_above else by0

                _draw_dashed_line(
                    edraw,
                    px,
                    anchor_y,
                    px,
                    badge_edge_y,
                    color=_blend_alpha(pcol, int(215 * alpha_scale)),
                    width=max(1, sc(1.4)),
                    dash=sc(4),
                    gap=sc(3),
                )
                r_out = sc(5.0)
                r_in = sc(2.5)
                edraw.ellipse(
                    [px - r_out, anchor_y - r_out, px + r_out, anchor_y + r_out],
                    fill=_blend_alpha(pcol, int(75 * alpha_scale)),
                )
                edraw.ellipse(
                    [px - r_in, anchor_y - r_in, px + r_in, anchor_y + r_in],
                    fill=_blend_alpha(pcol, int(255 * alpha_scale)),
                )

                bg_a = int(theme.pin_bg[3] * alpha_scale)
                edraw.rounded_rectangle(
                    [bx0, by0, bx1, by1],
                    radius=sc(5),
                    fill=(theme.pin_bg[0], theme.pin_bg[1], theme.pin_bg[2], bg_a),
                    outline=_blend_alpha(pcol, int(225 * alpha_scale)),
                    width=max(1, sc(1.3)),
                )
                dot_r = sc(3.2)
                dot_cx = bx0 + sc(9)
                dot_cy = (by0 + by1) / 2
                edraw.ellipse(
                    [dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r],
                    fill=_blend_alpha(pcol, int(255 * alpha_scale)),
                )
                edraw.text(
                    (bx0 + sc(16), by0 + (bh - th) / 2 - tb[1]),
                    ev.label,
                    font=pin_font,
                    fill=_blend_alpha(theme.pin_text, int(255 * alpha_scale)),
                )
            img = Image.alpha_composite(img, pin_layer)

        # 7. Broadcast HUD Header (with separate alpha layer for translucent pills)
        if cfg.show_hud:
            hud_bg_layer, hud_bg_draw = _new_layer()
            hud_fg_layer, hud_fg_draw = _new_layer()
            self._draw_hud(hud_bg_draw, hud_fg_draw, W, pad_x, pad_top, hud_h, sc, active_bar, last_full_idx)
            img = Image.alpha_composite(img, hud_bg_layer)
            img = Image.alpha_composite(img, hud_fg_layer)

        # 8. Bottom Playback Progress Bar & Optional Watermark
        chrome_layer, chdraw = _new_layer()
        prog_y0 = H - progress_h - sc(4)
        prog_y1 = H - sc(4)
        chdraw.rounded_rectangle(
            [chart_left, prog_y0, chart_right, prog_y1],
            radius=sc(2),
            fill=(*theme.progress_track, 220),
        )
        fill_w = max(sc(4), int((chart_right - chart_left) * progress))
        chdraw.rounded_rectangle(
            [chart_left, prog_y0, chart_left + fill_w, prog_y1],
            radius=sc(2),
            fill=(*theme.progress_fill, 240),
        )

        if cfg.watermark:
            wm_font = load_font(theme.mono_font, sc(10))
            wb = chdraw.textbbox((0, 0), cfg.watermark, font=wm_font)
            chdraw.text(
                (chart_right - (wb[2] - wb[0]) - sc(8), price_bottom - (wb[3] - wb[1]) - sc(8)),
                cfg.watermark,
                font=wm_font,
                fill=(*theme.text_muted, 130),
            )
        img = Image.alpha_composite(img, chrome_layer)

        if ss > 1:
            img = img.resize((cfg.width, cfg.height), Image.Resampling.LANCZOS)
        return img if cfg.transparent else img.convert("RGB")

    def _draw_hud(
        self,
        bg_draw: ImageDraw.ImageDraw,
        fg_draw: ImageDraw.ImageDraw,
        W: int,
        pad_x: int,
        pad_top: int,
        hud_h: int,
        sc,
        active_bar: Bar,
        active_idx: int,
    ) -> None:
        theme = self.theme
        ds = self.dataset
        first_open = ds.bars[0].open
        delta = active_bar.close - first_open
        pct = (delta / first_open * 100.0) if first_open > 0 else 0.0
        is_pos = delta >= 0
        delta_col = theme.up_body if is_pos else theme.down_body

        hud_bottom = pad_top + hud_h
        bg_draw.line(
            [(pad_x, hud_bottom), (W - pad_x, hud_bottom)],
            fill=(*theme.panel_border, 220),
            width=max(1, sc(1)),
        )

        sym_font = load_font(theme.mono_bold_font, sc(12))
        title_font = load_font(theme.title_font, sc(22))
        sub_font = load_font(theme.label_font, sc(12))
        legend_font = load_font(theme.mono_font, sc(11))

        sb = fg_draw.textbbox((0, 0), ds.symbol, font=sym_font)
        sw, sh = sb[2] - sb[0], sb[3] - sb[1]
        sym_w = sw + sc(16)
        sym_h = sh + sc(10)
        sym_y = pad_top + sc(4)
        bg_draw.rounded_rectangle(
            [pad_x, sym_y, pad_x + sym_w, sym_y + sym_h],
            radius=sc(4),
            fill=(*theme.accent, 255),
        )
        sym_fg = (12, 16, 24, 255) if theme.is_dark and sum(theme.accent) > 380 else (255, 255, 255, 255)
        fg_draw.text(
            (pad_x + sc(8), sym_y + (sym_h - sh) / 2 - sb[1]),
            ds.symbol,
            font=sym_font,
            fill=sym_fg,
        )

        title_x = pad_x + sym_w + sc(12)
        tb = fg_draw.textbbox((0, 0), ds.title, font=title_font)
        fg_draw.text(
            (title_x, pad_top + sc(2) - tb[1]),
            ds.title,
            font=title_font,
            fill=(*theme.text_primary, 255),
        )

        if ds.subtitle:
            sub_y = pad_top + sc(34)
            sub_b = fg_draw.textbbox((0, 0), ds.subtitle, font=sub_font)
            fg_draw.text(
                (pad_x, sub_y - sub_b[1]),
                ds.subtitle,
                font=sub_font,
                fill=(*theme.text_secondary, 235),
            )

        leg_x = pad_x
        leg_y = pad_top + sc(58)
        legend_items: list[tuple[RGB, str]] = []
        for k_idx, (period, values) in enumerate(self.series.smas.items()):
            col = theme.sma_colors[k_idx % len(theme.sma_colors)]
            val = values[active_idx]
            val_s = format_price(val, ds.currency) if val is not None else "—"
            legend_items.append((col, f"SMA{period} {val_s}"))
        for k_idx, (period, values) in enumerate(self.series.emas.items()):
            col = theme.ema_colors[k_idx % len(theme.ema_colors)]
            val = values[active_idx]
            val_s = format_price(val, ds.currency) if val is not None else "—"
            legend_items.append((col, f"EMA{period} {val_s}"))
        if self.config.show_bollinger:
            legend_items.append((theme.bb_line, f"BB({self.config.bollinger_period},{self.config.bollinger_std:g})"))

        for col, text in legend_items:
            lb = fg_draw.textbbox((0, 0), text, font=legend_font)
            lw, lh = lb[2] - lb[0], lb[3] - lb[1]
            pill_w = lw + sc(22)
            pill_h = lh + sc(9)
            bg_draw.rounded_rectangle(
                [leg_x, leg_y, leg_x + pill_w, leg_y + pill_h],
                radius=sc(4),
                fill=(*theme.hud_pill_bg, 235),
                outline=(*theme.panel_border, 190),
                width=max(1, sc(1)),
            )
            fg_draw.ellipse(
                [leg_x + sc(6), leg_y + pill_h / 2 - sc(3.5), leg_x + sc(13), leg_y + pill_h / 2 + sc(3.5)],
                fill=(*col, 255),
            )
            fg_draw.text(
                (leg_x + sc(17), leg_y + (pill_h - lh) / 2 - lb[1]),
                text,
                font=legend_font,
                fill=(*theme.text_secondary, 255),
            )
            leg_x += pill_w + sc(8)

        right_edge = W - pad_x
        price_font = load_font(theme.mono_bold_font, sc(26))
        pct_font = load_font(theme.mono_bold_font, sc(13))
        ohlc_font = load_font(theme.mono_font, sc(11.5))

        sign = "+" if is_pos else ""
        pct_str = f"{sign}{pct:.2f}%"
        pb = fg_draw.textbbox((0, 0), pct_str, font=pct_font)
        pw, ph = pb[2] - pb[0], pb[3] - pb[1]
        tri_w = sc(8)
        tri_gap = sc(6)
        pct_pill_w = tri_w + tri_gap + pw + sc(16)
        pct_pill_h = ph + sc(10)
        pct_x0 = right_edge - pct_pill_w
        pct_y0 = pad_top + sc(6)
        bg_draw.rounded_rectangle(
            [pct_x0, pct_y0, right_edge, pct_y0 + pct_pill_h],
            radius=sc(4),
            fill=(*delta_col, 34),
            outline=(*delta_col, 210),
            width=max(1, sc(1)),
        )
        tri_x = pct_x0 + sc(8)
        tri_cy = pct_y0 + pct_pill_h / 2
        tri_h = sc(6)
        if is_pos:
            tri_pts = [(tri_x + tri_w / 2, tri_cy - tri_h / 2), (tri_x, tri_cy + tri_h / 2), (tri_x + tri_w, tri_cy + tri_h / 2)]
        else:
            tri_pts = [(tri_x, tri_cy - tri_h / 2), (tri_x + tri_w, tri_cy - tri_h / 2), (tri_x + tri_w / 2, tri_cy + tri_h / 2)]
        fg_draw.polygon(tri_pts, fill=(*delta_col, 255))
        fg_draw.text(
            (tri_x + tri_w + tri_gap, pct_y0 + (pct_pill_h - ph) / 2 - pb[1]),
            pct_str,
            font=pct_font,
            fill=(*delta_col, 255),
        )

        price_str = format_price(active_bar.close, ds.currency)
        prb = fg_draw.textbbox((0, 0), price_str, font=price_font)
        prw = prb[2] - prb[0]
        fg_draw.text(
            (pct_x0 - prw - sc(14), pad_top + sc(2) - prb[1]),
            price_str,
            font=price_font,
            fill=(*theme.text_primary, 255),
        )

        ohlc_str = (
            f"{active_bar.date}   "
            f"O {format_price(active_bar.open, '')}  "
            f"H {format_price(active_bar.high, '')}  "
            f"L {format_price(active_bar.low, '')}  "
            f"C {format_price(active_bar.close, '')}  "
            f"V {format_volume(active_bar.volume)}"
        )
        ob = fg_draw.textbbox((0, 0), ohlc_str, font=ohlc_font)
        ow = ob[2] - ob[0]
        fg_draw.text(
            (right_edge - ow, pad_top + sc(60) - ob[1]),
            ohlc_str,
            font=ohlc_font,
            fill=(*theme.text_secondary, 240),
        )


def render_frame(
    dataset: Dataset,
    config: ChartConfig | None = None,
    progress: float = 1.0,
) -> Image.Image:
    """Convenience wrapper to render a single candlestick frame."""
    return CandleRenderer(dataset, config).render_frame(progress=progress)
