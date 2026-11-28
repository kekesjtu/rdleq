"""Publish the MaterialMap and plots from the same successful run."""

from collections.abc import Iterable
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import Grid
from .equivalence import Mode
from .materialmap import LayerValues, write_materialmap
from .plotting import GALLERY, GRIDS, HEATMAPS, plot_grid, plot_layers, write_gallery


PLOTS = (HEATMAPS, GRIDS, GALLERY)
PUBLISH_LOCK = ".rdleq-publish.lock"


def _publish(staged: Path, destination: Path, filenames: tuple[str, ...]) -> None:
    previous = staged.parent / "previous"
    previous.mkdir()
    lock = destination / PUBLISH_LOCK
    try:
        with lock.open("x"):
            pass
    except FileExistsError as error:
        raise ValueError(f"输出目录正在发布产物 {destination}") from error
    try:
        with ExitStack() as rollback:
            for filename in filenames:
                target = destination / filename
                if target.exists() or target.is_symlink():
                    backup = target.rename(previous / filename)
                    rollback.callback(backup.rename, target)
                installed = (staged / filename).rename(target)
                rollback.callback(installed.rename, staged / filename)
            rollback.pop_all()
    finally:
        lock.unlink()


def write_artifacts(
    output: Path, grid: Grid, layers: Iterable[LayerValues], mode: Mode,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    mode_label = f"Mode {mode.value} ({mode.name})"
    with TemporaryDirectory(dir=output.parent, prefix=".rdleq-") as workspace:
        staged = Path(workspace) / "artifacts"
        staged.mkdir()
        entries: list[tuple[str, str]] = []
        write_materialmap(
            staged / output.name, grid,
            plot_layers(grid, layers, staged / HEATMAPS, entries, mode_label),
        )
        plot_grid(grid, staged / GRIDS)
        write_gallery(staged / GALLERY, output.name, entries, mode_label)
        _publish(staged, output.parent, (*PLOTS, output.name))
