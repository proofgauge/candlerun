# candlerun

Broadcast-grade **animated financial candlestick, moving-average, volume & event-annotation playback video renderer** for YouTube finance, economics, and market-history channels — 100% CPU-only.

![candlerun animated candlestick playback](docs/demo.gif)

## 4-Theme Showcase

![candlerun 4-theme proof sheet](docs/proof-sheet.png)

## Key Features

- **Flexible Data Input**: Load OHLCV data from CSV (`date,open,high,low,close,volume`) or JSON, attach event callout pins (`date,label,kind`), or start immediately from 4 deterministic historical-style sample datasets (`market-crash`, `tech-bubble`, `commodity-surge`, `rate-cycle`).
- **Broadcast Charting & Overlays**:
  - 2× supersampled OHLC candlesticks with crisp anti-aliased wicks and bodies (including classic hollow up-candles in `wsj-print`).
  - Configurable **SMA** & **EMA** moving averages plus optional **Bollinger Bands** translucent channel.
  - Bottom **Volume Histogram** colored by candle direction with peak scale readout.
  - **Dynamic Y-Axis Auto-Framing** that smoothly eases viewport bounds as playback reveals new candles.
  - **Live OHLCV HUD Header** displaying live price, cumulative % change pill, active indicator readouts, and current date.
  - **Collision-Free Animated Event Callout Pins** (`crash`, `rate_cut`, `breakout`, `bubble`, `milestone`) paired with **Shaded Regime Zones**.
- **4 Studio & Editorial Themes**:
  - `bloomberg-terminal` — High-contrast obsidian terminal with amber accents, emerald/crimson candles, and tabular monospace telemetry.
  - `ft-editorial` — Financial Times warm salmon-ivory paper, serif headlines, and FT teal/claret ink.
  - `tradingview-clean` — Modern dark-slate charting canvas with emerald/coral candles.
  - `wsj-print` — Classic financial newspaper aesthetic on warm newsprint with serif typography and hollow up-candles.
- **Multi-Format Export**: PNG, palette-optimized animated GIF, H.264 MP4, and **transparent-alpha VP9 WebM** (`yuva420p`) for direct compositing in Premiere, DaVinci Resolve, or Final Cut.
- **Local Web Studio (`candlerun studio`)**: Built-in dark-mode local HTTP studio with OHLCV/event editors, indicator toggles, theme switcher, live timeline scrubber, and one-click export.

## Installation

```bash
pip install .
```

Requires Python 3.10+, Pillow, NumPy, and `ffmpeg` on `PATH` for MP4/WebM/GIF encoding.

## CLI Usage

```bash
# Render built-in Market Crash & Recovery sample as MP4
candlerun render --sample market-crash --theme bloomberg-terminal --bollinger --output crash.mp4

# Render custom OHLCV CSV + event pins in FT Editorial style as GIF
candlerun render --input prices.csv --events events.csv --theme ft-editorial --output story.gif

# Render transparent-alpha VP9 WebM overlay for video editors
candlerun render --sample commodity-surge --theme tradingview-clean --transparent --output overlay.webm

# List all themes and sample datasets
candlerun themes
candlerun samples

# Launch local dark-mode Studio Web UI
candlerun studio --port 8765
```

## Python API

```python
from candlerun import ChartConfig, get_sample_dataset, render_mp4, render_png

dataset = get_sample_dataset("market-crash")
config = ChartConfig(
    width=1280,
    height=720,
    fps=24,
    duration=6.0,
    theme="bloomberg-terminal",
    sma_periods=(20,),
    ema_periods=(50,),
    show_bollinger=True,
)

render_png(dataset, config, "frame.png", progress=1.0)
render_mp4(dataset, config, "playback.mp4")
```

## License

MIT License — see [LICENSE](LICENSE).
