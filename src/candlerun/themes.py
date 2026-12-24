"""Broadcast and editorial financial chart themes."""

from __future__ import annotations

from dataclasses import dataclass

RGBA = tuple[int, int, int, int]
RGB = tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    """Complete visual specification for a candlerun chart theme."""

    name: str
    display_name: str
    description: str
    is_dark: bool

    # Surfaces
    bg: RGB
    panel_bg: RGB
    panel_border: RGB
    grid: RGB
    axis_line: RGB

    # Typography
    title_font: str
    label_font: str
    mono_font: str
    mono_bold_font: str
    text_primary: RGB
    text_secondary: RGB
    text_muted: RGB
    accent: RGB

    # Candlesticks & Volume
    up_body: RGB
    up_wick: RGB
    down_body: RGB
    down_wick: RGB
    up_volume: RGBA
    down_volume: RGBA
    hollow_up: bool = False

    # Indicators
    sma_colors: tuple[RGB, ...] = ((56, 189, 248), (129, 140, 248))
    ema_colors: tuple[RGB, ...] = ((245, 158, 11), (244, 114, 182))
    bb_line: RGB = (167, 139, 250)
    bb_fill: RGBA = (167, 139, 250, 26)

    # Event pin colors by kind
    pin_crash: RGB = (239, 68, 68)
    pin_rate_cut: RGB = (56, 189, 248)
    pin_breakout: RGB = (16, 185, 129)
    pin_bubble: RGB = (245, 158, 11)
    pin_milestone: RGB = (168, 85, 247)
    pin_bg: RGBA = (17, 24, 39, 238)
    pin_text: RGB = (248, 250, 252)
    pin_border: RGB = (71, 85, 105)

    # Regime zone fills (RGBA)
    regime_crash: RGBA = (239, 68, 68, 24)
    regime_rally: RGBA = (16, 185, 129, 22)
    regime_bubble: RGBA = (245, 158, 11, 24)
    regime_rate_cut: RGBA = (56, 189, 248, 22)
    regime_neutral: RGBA = (148, 163, 184, 20)

    # HUD & Live price tag
    hud_pill_bg: RGB = (22, 30, 44)
    progress_track: RGB = (30, 41, 59)
    progress_fill: RGB = (255, 159, 28)

    def pin_color(self, kind: str) -> RGB:
        mapping = {
            "crash": self.pin_crash,
            "rate_cut": self.pin_rate_cut,
            "breakout": self.pin_breakout,
            "bubble": self.pin_bubble,
            "milestone": self.pin_milestone,
        }
        return mapping.get(kind.lower().strip(), self.accent)

    def regime_fill(self, kind: str) -> RGBA:
        mapping = {
            "crash": self.regime_crash,
            "rally": self.regime_rally,
            "bubble": self.regime_bubble,
            "rate_cut": self.regime_rate_cut,
        }
        return mapping.get(kind.lower().strip(), self.regime_neutral)


THEMES: dict[str, Theme] = {
    "bloomberg-terminal": Theme(
        name="bloomberg-terminal",
        display_name="Bloomberg Terminal",
        description="High-contrast obsidian terminal with amber accents, emerald/crimson candles, and tabular monospace telemetry.",
        is_dark=True,
        bg=(9, 13, 20),
        panel_bg=(14, 20, 30),
        panel_border=(34, 46, 66),
        grid=(26, 36, 52),
        axis_line=(52, 68, 92),
        title_font="sans_bold",
        label_font="sans_semibold",
        mono_font="mono_regular",
        mono_bold_font="mono_bold",
        text_primary=(242, 246, 252),
        text_secondary=(176, 190, 210),
        text_muted=(118, 136, 160),
        accent=(255, 166, 36),
        up_body=(0, 214, 138),
        up_wick=(20, 232, 156),
        down_body=(255, 75, 92),
        down_wick=(255, 102, 116),
        up_volume=(0, 214, 138, 105),
        down_volume=(255, 75, 92, 105),
        sma_colors=((56, 189, 248), (125, 211, 252)),
        ema_colors=((255, 166, 36), (244, 114, 182)),
        bb_line=(148, 128, 255),
        bb_fill=(148, 128, 255, 26),
        pin_crash=(255, 75, 92),
        pin_rate_cut=(56, 189, 248),
        pin_breakout=(0, 214, 138),
        pin_bubble=(255, 166, 36),
        pin_milestone=(180, 140, 255),
        pin_bg=(16, 23, 36, 242),
        pin_text=(245, 248, 252),
        pin_border=(64, 84, 112),
        regime_crash=(255, 75, 92, 24),
        regime_rally=(0, 214, 138, 22),
        regime_bubble=(255, 166, 36, 24),
        regime_rate_cut=(56, 189, 248, 22),
        regime_neutral=(148, 163, 184, 20),
        hud_pill_bg=(22, 31, 46),
        progress_track=(26, 36, 52),
        progress_fill=(255, 166, 36),
    ),
    "ft-editorial": Theme(
        name="ft-editorial",
        display_name="FT Editorial",
        description="Warm Financial Times salmon-ivory paper with serif headlines, FT teal & claret ink, and refined editorial rules.",
        is_dark=False,
        bg=(255, 241, 229),
        panel_bg=(250, 233, 218),
        panel_border=(214, 194, 178),
        grid=(228, 210, 195),
        axis_line=(176, 156, 142),
        title_font="serif_bold",
        label_font="sans_semibold",
        mono_font="mono_regular",
        mono_bold_font="mono_bold",
        text_primary=(38, 42, 51),
        text_secondary=(92, 86, 82),
        text_muted=(128, 120, 114),
        accent=(153, 15, 61),
        up_body=(13, 118, 128),
        up_wick=(13, 118, 128),
        down_body=(153, 15, 61),
        down_wick=(153, 15, 61),
        up_volume=(13, 118, 128, 95),
        down_volume=(153, 15, 61, 95),
        sma_colors=((15, 84, 153), (95, 145, 190)),
        ema_colors=((204, 102, 51), (138, 75, 124)),
        bb_line=(124, 82, 149),
        bb_fill=(124, 82, 149, 26),
        pin_crash=(153, 15, 61),
        pin_rate_cut=(15, 84, 153),
        pin_breakout=(13, 118, 128),
        pin_bubble=(194, 106, 26),
        pin_milestone=(102, 58, 126),
        pin_bg=(255, 248, 242, 244),
        pin_text=(38, 42, 51),
        pin_border=(198, 178, 162),
        regime_crash=(153, 15, 61, 20),
        regime_rally=(13, 118, 128, 20),
        regime_bubble=(204, 102, 51, 22),
        regime_rate_cut=(15, 84, 153, 20),
        regime_neutral=(120, 110, 100, 18),
        hud_pill_bg=(242, 223, 207),
        progress_track=(228, 210, 195),
        progress_fill=(153, 15, 61),
    ),
    "tradingview-clean": Theme(
        name="tradingview-clean",
        display_name="TradingView Clean",
        description="Modern crisp dark-slate charting canvas with emerald/coral candles and sharp technical overlays.",
        is_dark=True,
        bg=(19, 23, 34),
        panel_bg=(24, 29, 42),
        panel_border=(42, 48, 66),
        grid=(32, 38, 52),
        axis_line=(58, 66, 86),
        title_font="sans_bold",
        label_font="sans_semibold",
        mono_font="mono_regular",
        mono_bold_font="mono_bold",
        text_primary=(234, 238, 246),
        text_secondary=(166, 176, 198),
        text_muted=(120, 130, 152),
        accent=(41, 98, 255),
        up_body=(38, 166, 154),
        up_wick=(48, 186, 174),
        down_body=(239, 83, 80),
        down_wick=(246, 104, 100),
        up_volume=(38, 166, 154, 98),
        down_volume=(239, 83, 80, 98),
        sma_colors=((41, 121, 255), (100, 181, 246)),
        ema_colors=((255, 152, 0), (236, 64, 122)),
        bb_line=(126, 87, 194),
        bb_fill=(126, 87, 194, 28),
        pin_crash=(239, 83, 80),
        pin_rate_cut=(41, 182, 246),
        pin_breakout=(38, 166, 154),
        pin_bubble=(255, 167, 38),
        pin_milestone=(171, 71, 188),
        pin_bg=(26, 32, 46, 242),
        pin_text=(238, 242, 248),
        pin_border=(66, 76, 98),
        regime_crash=(239, 83, 80, 24),
        regime_rally=(38, 166, 154, 22),
        regime_bubble=(255, 167, 38, 24),
        regime_rate_cut=(41, 182, 246, 22),
        regime_neutral=(148, 163, 184, 20),
        hud_pill_bg=(30, 36, 52),
        progress_track=(34, 40, 56),
        progress_fill=(41, 98, 255),
    ),
    "wsj-print": Theme(
        name="wsj-print",
        display_name="WSJ Print",
        description="Classic financial newspaper aesthetic on warm newsprint with crisp slate/charcoal ink, serif display type, and disciplined accents.",
        is_dark=False,
        bg=(247, 246, 242),
        panel_bg=(241, 239, 233),
        panel_border=(204, 200, 190),
        grid=(222, 218, 208),
        axis_line=(140, 136, 128),
        title_font="serif_bold",
        label_font="sans_semibold",
        mono_font="mono_regular",
        mono_bold_font="mono_bold",
        text_primary=(24, 24, 24),
        text_secondary=(76, 76, 74),
        text_muted=(118, 116, 112),
        accent=(36, 66, 94),
        up_body=(34, 96, 78),
        up_wick=(34, 96, 78),
        down_body=(172, 54, 44),
        down_wick=(172, 54, 44),
        up_volume=(34, 96, 78, 88),
        down_volume=(172, 54, 44, 88),
        hollow_up=True,
        sma_colors=((36, 84, 116), (92, 118, 138)),
        ema_colors=((166, 108, 36), (110, 74, 98)),
        bb_line=(112, 118, 124),
        bb_fill=(112, 118, 124, 24),
        pin_crash=(172, 54, 44),
        pin_rate_cut=(36, 84, 116),
        pin_breakout=(34, 96, 78),
        pin_bubble=(166, 108, 36),
        pin_milestone=(74, 74, 74),
        pin_bg=(252, 251, 248, 246),
        pin_text=(24, 24, 24),
        pin_border=(172, 168, 158),
        regime_crash=(172, 54, 44, 18),
        regime_rally=(34, 96, 78, 18),
        regime_bubble=(166, 108, 36, 18),
        regime_rate_cut=(36, 84, 116, 18),
        regime_neutral=(120, 120, 116, 18),
        hud_pill_bg=(233, 230, 222),
        progress_track=(218, 214, 204),
        progress_fill=(36, 66, 94),
    ),
}


def get_theme(name: str) -> Theme:
    """Look up a theme by name."""
    key = name.strip().lower()
    if key not in THEMES:
        available = ", ".join(sorted(THEMES))
        raise KeyError(f"Unknown theme '{name}'. Available: {available}")
    return THEMES[key]


def list_themes() -> list[Theme]:
    """Return all built-in themes in display order."""
    return list(THEMES.values())
