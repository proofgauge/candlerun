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

## Importing a timeline

Try these two fictional files in the same directory. Save the first as `bars.csv`.

```csv
date,open,high,low,close,volume
2024-01-08,8,10,7,9,200
2024-01-05,6,9,5,8,100
```

Save the second as `events.csv`.

```csv
date,label,kind,subtitle
2024-01-06,Field check,default,Weekend
2030-01-01,Future,default,After chart
```

```bash
candlerun render -i bars.csv -e events.csv --width 480 --height 270 --supersample 1 --no-hud --no-volume -o chart.png
```

The chart starts on January 5. **Field check** appears on January 8, the next bar after the weekend. The 2030 pin falls outside the chart and is omitted. A shaded zone covers only bars within its inclusive dates. A zone spanning just the weekend would be invisible.

- Use UTF-8 CSV or JSON. Each bar needs a time and finite `open`, `high`, `low` and `close` values. Volume defaults to zero. Every event needs a time and a label. Studio preserves fractional values and the optional `subtitle` field when it writes CSV.
- Use `date`, `time` or `timestamp` for bars and pins. Separate date and clock columns work together. ISO dates and timestamps are sorted before indicators are calculated. Explicit offsets are compared in UTC and unzoned times are treated as UTC. A daily bar represents its whole UTC day. A date-only pin on an intraday chart selects the first bar of that day or the next available bar within range.
- Use `HH:MM` for one session, or numeric timestamps in one unit. Other text labels retain input order and match exactly. Duplicate bar times and mixed time conventions are rejected.
- Choose a separate output file. The CLI exits with status 2 on an input collision, even with `--format png`. In Python, pass the dataset and event list from `load_csv`, `load_json` and `load_events_csv` directly to keep the same protection. These exporters raise `ValueError` on a collision. Pasted text and rows rebuilt as plain lists carry no source path.

Run `python -m pytest -q tests/test_input_timeline.py` to check file protection, import order, Studio round trips and the pixels in the first and last frames.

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

## Replacing an existing export

For candlestick stills and animations, choose a regular file in a writable directory with enough room for a new copy. The exporter prepares the replacement beside the destination. It only replaces the previous file after a successful write and a nonempty result. Symlinks and directory destinations are rejected for these file outputs. A nonempty file can still contain invalid media.

For the Pillow animation path, delays now use rounded cumulative GIF clock ticks (10 ms). A one-second 30 fps animation gets 1000 ms of encoded delays instead of 900 ms. Use a positive rate up to 100 fps. Players can still apply their own minimum delays.

Covered entry points include `render_png`, `render_gif`, `render_mp4`, `render_webm`. Run `python -m pytest -q tests/test_output_commit.py` to exercise interrupted and successful writes.

## Interrupted exports

MP4, WebM and FFmpeg GIF writers check frame dimensions and counts before publishing the output. A rendering exception or keyboard interrupt stops the encoder and leaves any existing export in place. Diagnostics go to a temporary file while frames are sent, so a full error pipe cannot block the render. Only the final 2 KiB are included in encoder errors. Allow space on the temporary volume for logs.

FFmpeg GIF export uses a lossless FFV1 intermediate in the temporary directory to preserve odd chart dimensions and edges. Budget space for this file during both palette passes.

### Encoder time limit

The streaming FFmpeg writer allows 300 seconds for each frame write and
another 300 seconds for the final flush and encoder exit. Rendering time
between writes does not consume this allowance. If the encoder stops reading
or fails to exit in time, the writer stops it and preserves the previous
output. The error identifies the frame or finalization step.

Set `CANDLERUN_ENCODER_TIMEOUT` to a positive number of seconds up to 86400
before starting the process to change this limit. Slow storage and long
finalization steps may need a larger allowance. This setting applies to
the streaming writer only.

### Small screens

At widths up to 800 pixels, use the Settings and Preview links to switch between the editor and preview on one scrolling page. Resizing the page leaves the export dimensions unchanged.

To check the layout locally, start `candlerun studio` on the loopback address.
With Node.js, Playwright and Chromium installed, run the command below in a
second terminal. Set `STUDIO_URL` to the local URL printed by Studio.
The test checks the actual page at eight widths from 320 to 1280 pixels.
Playwright is only needed for this test.

```sh
node tests/check-studio.cjs "$STUDIO_URL"
```
