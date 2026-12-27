"""Local dark-mode Web UI (candlerun studio) using Python stdlib HTTP server."""

from __future__ import annotations

import io
import json
import tempfile
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .data import (
    dataset_to_csv_text,
    events_to_csv_text,
    get_sample_dataset,
    list_sample_datasets,
    load_csv_text,
    load_events_csv_text,
)
from .exporter import render_gif, render_mp4, render_png, render_webm
from .models import ChartConfig, Dataset
from .renderer import CandleRenderer
from .themes import list_themes

STUDIO_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>candlerun studio</title>
  <style>
:root { color-scheme: dark; }
    :root {
      --bg: #0a0e14;
      --panel: #111722;
      --border: #243044;
      --text: #e8eef6;
      --muted: #8ea0b8;
      --accent: #ffa624;
      --accent2: #00d68a;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      display: grid;
      grid-template-columns: 380px 1fr;
      min-height: 100vh;
    }
    aside {
      background: var(--panel);
      border-right: 1px solid var(--border);
      padding: 18px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    header h1 {
      margin: 0;
      font-size: 18px;
      letter-spacing: 0.04em;
      color: var(--accent);
    }
    header p {
      margin: 4px 0 0;
      font-size: 12px;
      color: var(--muted);
    }
    label {
      display: block;
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      margin-bottom: 5px;
    }
    select, input[type="text"], input[type="number"], textarea {
      width: 100%;
      background: #0b1018;
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 8px 10px;
      font-size: 12px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }
    textarea { min-height: 108px; resize: vertical; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .toggles { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 10px; }
    .toggle {
      display: flex;
      align-items: center;
      gap: 7px;
      font-size: 12px;
      color: var(--text);
      cursor: pointer;
    }
    main {
      padding: 20px 24px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      align-items: center;
    }
    .stage {
      width: 100%;
      max-width: 1120px;
      background: #06090e;
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      aspect-ratio: 16 / 9;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .stage img { width: 100%; height: 100%; object-fit: contain; display: block; }
    .controls {
      width: 100%;
      max-width: 1120px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 18px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .scrubber-row { display: flex; align-items: center; gap: 12px; }
    .scrubber-row input[type="range"] { flex: 1; accent-color: var(--accent); }
    .btn-row { display: flex; flex-wrap: wrap; gap: 8px; }
    button {
      background: #1a2436;
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 8px 14px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }
    button.primary { background: var(--accent); color: #0a0e14; border-color: var(--accent); }
    button.secondary { background: var(--accent2); color: #0a0e14; border-color: var(--accent2); }
    button:hover { opacity: 0.92; }
    .status { font-size: 12px; color: var(--muted); font-family: ui-monospace, monospace; }

    /* Keep both work areas reachable when a second column no longer fits. */
    .studio-nav { display: none; }
    #studio-editor, #studio-preview { min-width: 0; }
    #status { max-width: 100%; overflow-wrap: anywhere; }
    :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
    @media (max-width: 800px) {
      html { scroll-padding-top: 52px; }
      body { display: block; height: auto; overflow: visible; }
      .studio-nav {
        display: flex;
        position: sticky;
        top: 0;
        z-index: 2;
        background: var(--bg);
        border-bottom: 1px solid var(--border);
      }
      .studio-nav a {
        flex: 1;
        color: var(--accent);
        text-align: center;
        padding: 13px 4px;
        font-size: 15px;
        font-weight: 600;
        text-underline-offset: 3px;
      }
      .studio-nav a:focus-visible { outline-offset: -3px; }
      aside { border-right: 0; padding: 14px; overflow: visible; }
      .row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .row > *, select, input, textarea { min-width: 0; max-width: 100%; }
      button, select, input:not([type="checkbox"]) { min-height: 44px; }
      select, textarea, input[type="text"], input[type="number"] { font-size: 16px; }
      button { white-space: normal; overflow-wrap: anywhere; }
      main { padding: 14px; overflow: visible; }
      .controls { padding: 10px; }
      .scrubber-row { gap: 8px; }
      .scrubber-row input[type="range"] { min-width: 0; margin: 0; }
      .btn-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .btn-row #status { grid-column: 1 / -1; }
      .toggles { grid-template-columns: 1fr; }
    }
    @media (max-width: 420px) {
      .row { grid-template-columns: minmax(0, 1fr); }
    }
  </style>
</head>
<body>
  <nav class="studio-nav" aria-label="Studio sections">
    <a href="#studio-editor">Settings</a>
    <a href="#studio-preview">Preview</a>
  </nav>
  <aside id="studio-editor" tabindex="-1" aria-label="Settings">
    <header>
      <h1>CANDLERUN STUDIO</h1>
      <p>Broadcast Financial Candlestick Playback Renderer</p>
    </header>
    <div class="row">
      <div>
        <label for="sample">Sample Dataset</label>
        <select id="sample"></select>
      </div>
      <div>
        <label for="theme">Theme</label>
        <select id="theme"></select>
      </div>
    </div>
    <div class="row">
      <div>
        <label for="symbol">Symbol</label>
        <input id="symbol" type="text" value="SPX" />
      </div>
      <div>
        <label for="title">Title</label>
        <input id="title" type="text" value="Market Playback" />
      </div>
    </div>
    <div class="row">
      <div>
        <label for="sma">SMA Periods (csv)</label>
        <input id="sma" type="text" value="20" />
      </div>
      <div>
        <label for="ema">EMA Periods (csv)</label>
        <input id="ema" type="text" value="50" />
      </div>
    </div>
    <div class="toggles">
      <label class="toggle"><input id="bollinger" type="checkbox" /> Bollinger Bands</label>
      <label class="toggle"><input id="volume" type="checkbox" checked /> Volume Panel</label>
      <label class="toggle"><input id="hud" type="checkbox" checked /> Live HUD</label>
      <label class="toggle"><input id="events_on" type="checkbox" checked /> Event Pins</label>
      <label class="toggle"><input id="regimes_on" type="checkbox" checked /> Regime Zones</label>
      <label class="toggle"><input id="transparent" type="checkbox" /> Alpha WebM</label>
    </div>
    <div>
      <label for="ohlcv">OHLCV CSV (date,open,high,low,close,volume)</label>
      <textarea id="ohlcv"></textarea>
    </div>
    <div>
      <label for="events_csv">Event Pins CSV (date,label,kind,subtitle)</label>
      <textarea id="events_csv" style="min-height: 78px;"></textarea>
    </div>
    <button class="primary" id="refreshBtn">Update Preview</button>
  </aside>
  <main id="studio-preview" tabindex="-1" aria-label="Preview">
    <div class="stage">
      <img id="preview" alt="candlerun live preview" />
    </div>
    <div class="controls">
      <div class="scrubber-row">
        <label for="progress" style="margin:0">Playback</label>
        <input id="progress" type="range" min="0" max="100" value="100" />
        <span id="progVal" style="font-family:monospace;font-size:12px;width:44px;text-align:right;">100%</span>
      </div>
      <div class="btn-row">
        <button class="primary" onclick="exportFile('png')">Export PNG</button>
        <button class="secondary" onclick="exportFile('gif')">Export GIF</button>
        <button onclick="exportFile('mp4')">Export MP4</button>
        <button onclick="exportFile('webm')">Export WebM</button>
        <span id="status" role="status" class="status" style="margin-left:auto;align-self:center;">Ready</span>
      </div>
    </div>
  </main>
  <script>
    const el = (id) => document.getElementById(id);
    let timer = null;

    async function init() {
      const meta = await (await fetch('/api/meta')).json();
      el('sample').innerHTML = meta.samples.map(s => '<option value="' + s + '">' + s + '</option>').join('');
      el('theme').innerHTML = meta.themes.map(t => '<option value="' + t.name + '">' + t.display_name + '</option>').join('');
      await loadSample(meta.samples[0]);
      el('sample').addEventListener('change', (e) => loadSample(e.target.value));
      ['theme','bollinger','volume','hud','events_on','regimes_on','transparent','sma','ema'].forEach(id => {
        el(id).addEventListener('change', refreshPreview);
      });
      el('progress').addEventListener('input', () => {
        el('progVal').textContent = el('progress').value + '%';
        clearTimeout(timer);
        timer = setTimeout(refreshPreview, 80);
      });
      el('refreshBtn').addEventListener('click', refreshPreview);
    }

    async function loadSample(name) {
      const res = await (await fetch('/api/sample?name=' + encodeURIComponent(name))).json();
      el('symbol').value = res.symbol;
      el('title').value = res.title;
      el('ohlcv').value = res.ohlcv_csv;
      el('events_csv').value = res.events_csv;
      refreshPreview();
    }

    function payload() {
      return {
        symbol: el('symbol').value,
        title: el('title').value,
        theme: el('theme').value,
        sma: el('sma').value,
        ema: el('ema').value,
        bollinger: el('bollinger').checked,
        volume: el('volume').checked,
        hud: el('hud').checked,
        show_events: el('events_on').checked,
        show_regimes: el('regimes_on').checked,
        transparent: el('transparent').checked,
        progress: Number(el('progress').value) / 100.0,
        sample: el('sample').value,
        ohlcv_csv: el('ohlcv').value,
        events_csv: el('events_csv').value
      };
    }

    async function refreshPreview() {
      el('status').textContent = 'Rendering preview...';
      const resp = await fetch('/api/preview', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload())
      });
      if (!resp.ok) {
        el('status').textContent = 'Error: ' + await resp.text();
        return;
      }
      const blob = await resp.blob();
      el('preview').src = URL.createObjectURL(blob);
      el('status').textContent = 'Preview updated';
    }

    async function exportFile(fmt) {
      el('status').textContent = 'Exporting ' + fmt.toUpperCase() + '...';
      const body = Object.assign(payload(), { format: fmt });
      const resp = await fetch('/api/export', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body)
      });
      if (!resp.ok) {
        el('status').textContent = 'Export failed: ' + await resp.text();
        return;
      }
      const blob = await resp.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'candlerun.' + fmt;
      a.click();
      el('status').textContent = 'Exported candlerun.' + fmt;
    }

    init();
  </script>
</body>
</html>
"""


def _parse_periods(raw: str | list[int] | None) -> tuple[int, ...]:
    if not raw:
        return ()
    if isinstance(raw, list):
        return tuple(int(x) for x in raw if int(x) > 1)
    out: list[int] = []
    for part in str(raw).split(","):
        part = part.strip()
        if part.isdigit() and int(part) > 1:
            out.append(int(part))
    return tuple(out)


def _build_from_payload(data: dict[str, Any]) -> tuple[Dataset, ChartConfig, float]:
    sample_name = str(data.get("sample", "market-crash"))
    base_ds = get_sample_dataset(sample_name)
    ohlcv_csv = str(data.get("ohlcv_csv", "")).strip()
    events_csv = str(data.get("events_csv", "")).strip()
    events = load_events_csv_text(events_csv) if events_csv else []
    if "ohlcv_csv" in data:
        ds = load_csv_text(ohlcv_csv, currency=base_ds.currency, events=events)
        # A custom series may overlap the example dates without sharing its annotations.
        if ds.bars == base_ds.bars:
            ds = replace(base_ds, events=events)
        if data.get("title"):
            ds.title = str(data["title"])
        if data.get("symbol"):
            ds.symbol = str(data["symbol"])
    elif "events_csv" in data:
        ds = replace(base_ds, events=events)
    else:
        ds = base_ds

    cfg = ChartConfig(
        width=int(data.get("width", 1280)),
        height=int(data.get("height", 720)),
        fps=int(data.get("fps", 20)),
        duration=float(data.get("duration", 4.5)),
        theme=str(data.get("theme", "bloomberg-terminal")),
        sma_periods=_parse_periods(data.get("sma", "20")),
        ema_periods=_parse_periods(data.get("ema", "50")),
        show_bollinger=bool(data.get("bollinger", False)),
        show_volume=bool(data.get("volume", True)),
        show_hud=bool(data.get("hud", True)),
        show_events=bool(data.get("show_events", True)),
        show_regimes=bool(data.get("show_regimes", True)),
        transparent=bool(data.get("transparent", False)),
        supersample=int(data.get("supersample", 2)),
    )
    progress = float(data.get("progress", 1.0))
    return ds, cfg, progress


class _StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_bytes(self, content: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/" or self.path.startswith("/index.html"):
            self._send_bytes(STUDIO_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if self.path == "/api/meta":
            meta = {
                "samples": list_sample_datasets(),
                "themes": [
                    {"name": t.name, "display_name": t.display_name, "is_dark": t.is_dark}
                    for t in list_themes()
                ],
            }
            self._send_bytes(json.dumps(meta).encode("utf-8"), "application/json")
            return
        if self.path.startswith("/api/sample"):
            qs = parse_qs(urlparse(self.path).query)
            name = qs.get("name", ["market-crash"])[0]
            ds = get_sample_dataset(name)
            payload = {
                "name": name,
                "symbol": ds.symbol,
                "title": ds.title,
                "subtitle": ds.subtitle,
                "ohlcv_csv": dataset_to_csv_text(ds),
                "events_csv": events_to_csv_text(ds.events),
            }
            self._send_bytes(json.dumps(payload).encode("utf-8"), "application/json")
            return
        self._send_bytes(b"Not found", "text/plain", HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except json.JSONDecodeError as exc:
            self._send_bytes(f"Invalid JSON: {exc}".encode(), "text/plain", HTTPStatus.BAD_REQUEST)
            return

        if self.path == "/api/preview":
            try:
                ds, cfg, prog = _build_from_payload(data)
                cfg.width = min(cfg.width, 1280)
                cfg.height = min(cfg.height, 720)
                cfg.supersample = 1
                img = CandleRenderer(ds, cfg).render_frame(progress=prog)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                self._send_bytes(buf.getvalue(), "image/png")
            except Exception as exc:  # noqa: BLE001
                self._send_bytes(str(exc).encode("utf-8"), "text/plain", HTTPStatus.BAD_REQUEST)
            return

        if self.path == "/api/export":
            try:
                ds, cfg, prog = _build_from_payload(data)
                fmt = str(data.get("format", "png")).lower()
                with tempfile.TemporaryDirectory(prefix="candlerun_studio_") as tmp:
                    out = Path(tmp) / f"export.{fmt}"
                    if fmt == "png":
                        render_png(ds, cfg, out, progress=prog)
                        mime = "image/png"
                    elif fmt == "gif":
                        render_gif(ds, cfg, out)
                        mime = "image/gif"
                    elif fmt == "mp4":
                        render_mp4(ds, cfg, out)
                        mime = "video/mp4"
                    elif fmt == "webm":
                        render_webm(ds, cfg, out)
                        mime = "video/webm"
                    else:
                        self._send_bytes(b"Unsupported format", "text/plain", HTTPStatus.BAD_REQUEST)
                        return
                    self._send_bytes(out.read_bytes(), mime)
            except Exception as exc:  # noqa: BLE001
                self._send_bytes(str(exc).encode("utf-8"), "text/plain", HTTPStatus.BAD_REQUEST)
            return

        self._send_bytes(b"Not found", "text/plain", HTTPStatus.NOT_FOUND)


def create_studio_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    """Create a configured local Studio HTTP server instance."""
    return ThreadingHTTPServer((host, port), _StudioHandler)


def run_studio(host: str = "127.0.0.1", port: int = 8765) -> None:
    """Run the local candlerun studio web server until interrupted."""
    server = create_studio_server(host=host, port=port)
    bound_host, bound_port = server.server_address[:2]
    print(f"candlerun studio listening on http://{bound_host}:{bound_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
