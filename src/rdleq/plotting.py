"""Render the shared grid and the three conductivity fields of each layer."""

import re
from collections.abc import Iterable, Iterator
from html import escape
from pathlib import Path
from urllib.parse import quote

import numpy as np
from matplotlib.colors import Normalize
from matplotlib.figure import Figure
from matplotlib.font_manager import get_font_names

from .config import Grid
from .equivalence import Properties
from .materialmap import LayerValues


HEATMAPS = "heatmaps"
GRIDS = "grids"
GALLERY = "index.html"
GRID_NAME = "cartesian-grid"
LAYER_FONTS = [
    "DejaVu Sans",
    *(name for name in ("Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC") if name in get_font_names()),
]


def _capture(values: Iterable[Properties], conductivity: np.ndarray) -> Iterator[Properties]:
    for row, value in enumerate(values):
        conductivity[row] = value[:3]
        yield value


def plot_layers(
    grid: Grid,
    layers: Iterable[LayerValues],
    directory: Path,
    entries: list[tuple[str, str]],
    mode: str,
) -> Iterator[LayerValues]:
    """Pass the five-tuples through to the writer and render one layer at a time."""
    directory.mkdir()
    conductivity = np.empty((grid.counts.y, grid.counts.x, 3))
    rows = conductivity.reshape(-1, 3)
    for index, (name, thickness, values) in enumerate(layers, start=1):
        yield name, thickness, _capture(values, rows)
        stem = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-_")[:64] or "layer"
        filename = f"{index:03d}-{stem}.png"
        _heatmap(directory / filename, grid, conductivity, name, mode)
        entries.append((name, filename))


def _heatmap(path: Path, grid: Grid, conductivity: np.ndarray, name: str, mode: str) -> None:
    fig = Figure(figsize=(11.5, 4.2), layout="constrained", facecolor="#f8faff")
    axes = fig.subplots(1, 3, sharex=True, sharey=True)
    extent = (*grid.bounds_mm.x, *grid.bounds_mm.y)
    minimum, maximum = float(conductivity.min()), float(conductivity.max())
    norm = Normalize(minimum, maximum)
    fig.suptitle(f"{name}  |  {mode}", fontfamily=LAYER_FONTS, fontsize=15, weight="bold", parse_math=False)
    for direction, label in enumerate(("kx", "ky", "kz")):
        axis = axes[direction]
        image = axis.imshow(
            conductivity[:, :, direction], extent=extent, origin="lower", interpolation="nearest",
            aspect="equal", cmap="viridis", norm=norm,
        )
        axis.set(title=label, xlabel="X [mm]")
    axes[0].set_ylabel("Y [mm]")
    fig.colorbar(
        image, ax=axes, orientation="horizontal", shrink=0.74, pad=0.11,
        label="Thermal conductivity [W/(m·K)]",
        ticks=[minimum] if minimum == maximum else None,
    )
    fig.savefig(path, dpi=150)
    fig.clear()


def _dimension(axis, start, end, label: str, *, vertical: bool = False) -> None:
    ink = "#244f7c"
    axis.annotate(
        "", xy=end, xytext=start, arrowprops={"arrowstyle": "<->", "color": ink, "lw": 1.3},
    )
    center = tuple((a + b) / 2 for a, b in zip(start, end))
    axis.annotate(
        label, xy=center, xytext=(-8, 0) if vertical else (0, -8), textcoords="offset points",
        rotation=90 if vertical else 0, ha="right" if vertical else "center",
        va="center" if vertical else "top", color=ink, fontsize=10,
    )


def _grid_lines(count: int) -> np.ndarray:
    stride = (count + 59) // 60
    return np.arange(stride, count, stride) / count


def _draw_grid_panel(axis, width: float, height: float, nx: int, ny: int) -> None:
    axis.set(xlim=(-0.25, 1.1), ylim=(-0.26, 1.1))
    axis.set_axis_off()
    axis.fill([0, 1, 1, 0], [0, 0, 1, 1], color="#eaf2fb", ec="#244f7c", lw=1.3)
    axis.vlines(_grid_lines(nx), 0, 1, color="#8aa6c5", lw=0.7)
    axis.hlines(_grid_lines(ny), 0, 1, color="#8aa6c5", lw=0.7)
    axis.vlines([0, 1], -0.12, 0, color="#8aa6c5", lw=0.8)
    axis.hlines([0, 1], -0.12, 0, color="#8aa6c5", lw=0.8)
    _dimension(axis, (0, -0.10), (1, -0.10), f"{width:.6g} mm")
    _dimension(axis, (-0.10, 0), (-0.10, 1), f"{height:.6g} mm", vertical=True)


def plot_grid(grid: Grid, directory: Path) -> None:
    directory.mkdir()
    nx, ny = grid.counts.x, grid.counts.y
    width = grid.bounds_mm.x[1] - grid.bounds_mm.x[0]
    height = grid.bounds_mm.y[1] - grid.bounds_mm.y[0]
    cell_width, cell_height = width / nx, height / ny
    fig = Figure(figsize=(9.8, 4.8), layout="constrained", facecolor="#f8faff")
    overview, detail = fig.subplots(1, 2, width_ratios=[1.6, 1])
    overview.set_aspect(height / width)
    detail.set_aspect(cell_height / cell_width)
    overview.set_title(f"Full grid  |  {nx} × {ny} cells", loc="left", weight="bold")
    detail.set_title("One cell", loc="left", weight="bold")
    _draw_grid_panel(overview, width, height, nx, ny)
    _draw_grid_panel(detail, cell_width, cell_height, 1, 1)
    if max(nx, ny) > 60:
        fig.supxlabel("The overview shows a subset of grid lines.", fontsize=9)
    fig.suptitle("XY grid dimensions", fontsize=15, weight="bold")
    for suffix in ("png", "svg"):
        fig.savefig(directory / f"{GRID_NAME}.{suffix}", dpi=150)
    fig.clear()


def write_gallery(path: Path, materialmap: str, entries: list[tuple[str, str]], mode: str) -> None:
    layers = "\n".join(
        f'<section><h2>{escape(name)}</h2><a href="{HEATMAPS}/{filename}">'
        f'<img loading="lazy" src="{HEATMAPS}/{filename}" alt="{escape(name)} 的 kx、ky、kz"></a></section>'
        for name, filename in entries
    )
    path.write_text(f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>rdleq {escape(mode)} · 热物性图表</title>
<style>
  body {{ margin: 2rem auto; padding: 0 1rem; max-width: 72rem; font: 16px system-ui, sans-serif; color: #172d48; }}
  section {{ margin: 2rem 0; }}
  img {{ display: block; width: 100%; height: auto; border: 1px solid #d4dfeb; }}
  a {{ color: #235689; }}
</style>
<h1>{escape(mode)} · 热物性图表</h1>
<p><a href="{quote(materialmap)}">MaterialMap JSON</a></p>
<section>
  <h2>网格尺寸</h2>
  <a href="{GRIDS}/{GRID_NAME}.svg"><img src="{GRIDS}/{GRID_NAME}.png" alt="整体和单元 XY 尺寸"></a>
</section>
{layers}
</html>
""", encoding="utf-8")
