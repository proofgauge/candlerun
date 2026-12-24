"""candlerun — Broadcast-grade animated financial candlestick video renderer."""

from .data import (
    dataset_to_csv_text,
    events_to_csv_text,
    get_sample_dataset,
    list_sample_datasets,
    load_csv,
    load_csv_text,
    load_events_csv,
    load_events_csv_text,
    load_json,
)
from .exporter import (
    render_gif,
    render_mp4,
    render_png,
    render_proof_sheet,
    render_webm,
)
from .indicators import (
    compute_bollinger,
    compute_ema,
    compute_sma,
    format_price,
    format_volume,
    nice_ticks,
)
from .models import Bar, ChartConfig, Dataset, EventPin, RegimeZone
from .renderer import CandleRenderer, render_frame
from .studio import create_studio_server, run_studio
from .themes import THEMES, Theme, get_theme, list_themes

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "Bar",
    "EventPin",
    "RegimeZone",
    "Dataset",
    "ChartConfig",
    "Theme",
    "THEMES",
    "get_theme",
    "list_themes",
    "load_csv",
    "load_csv_text",
    "load_json",
    "load_events_csv",
    "load_events_csv_text",
    "dataset_to_csv_text",
    "events_to_csv_text",
    "get_sample_dataset",
    "list_sample_datasets",
    "compute_sma",
    "compute_ema",
    "compute_bollinger",
    "format_price",
    "format_volume",
    "nice_ticks",
    "CandleRenderer",
    "render_frame",
    "render_png",
    "render_gif",
    "render_mp4",
    "render_webm",
    "render_proof_sheet",
    "create_studio_server",
    "run_studio",
]
