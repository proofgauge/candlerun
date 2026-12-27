"""Keep the previous export readable until its replacement is ready."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from .models import Dataset


@contextmanager
def staged_output(destination: Path, dataset: Dataset | None = None) -> Iterator[Path]:
    """Preserve the extension for encoders and keep rename on one filesystem."""
    if destination.is_symlink() or (destination.exists() and not destination.is_file()):
        raise ValueError(f"Choose a regular output file: {destination}")
    if dataset is not None:
        # A missing parent followed by ".." may hide an existing link.
        target = destination.resolve()
        for source in dataset.input_paths():
            if source == target or (
                source.is_file() and target.is_file() and source.samefile(target)
            ):
                raise ValueError(f"Choose an output distinct from the input: {source}")
    destination.parent.mkdir(exist_ok=True, parents=True)
    if destination.is_symlink() or (destination.exists() and not destination.is_file()):
        raise ValueError(f"Choose a regular output file: {destination}")
    with TemporaryDirectory(prefix=".candlerun-", dir=destination.parent) as directory:
        staged = Path(directory) / destination.name
        yield staged
        if not staged.is_file() or not staged.stat().st_size:
            raise RuntimeError(f"No data produced for {destination.name}")
        if destination.is_file():
            staged.chmod(destination.stat().st_mode & 0o777)
        staged.replace(destination)


def gif_delays(count: int, fps: float) -> list[int]:
    """Round cumulative times to GIF ticks. Pillow takes milliseconds."""
    if not 0 < fps <= 100:
        raise ValueError("GIF frame rate must be positive and at most 100 fps")
    ticks = [round(index * 100 / fps) for index in range(count + 1)]
    return [10 * (end - start) for start, end in zip(ticks[:-1], ticks[1:], strict=True)]
