"""Command-line entry point and layer-by-layer material map pipeline."""

import argparse
import sys
from collections.abc import Iterator
from itertools import pairwise, repeat
from math import isfinite
from pathlib import Path

import yaml
from shapely.errors import GEOSException
from shapely.geometry import box

from .artifacts import PLOTS, PUBLISH_LOCK, write_artifacts
from .config import Config, Material, Sampling, read_config
from .equivalence import Mode, cell_properties, pure
from .geometry import LayerGeometry, Layouts
from .materialmap import LayerValues


def _lines(bounds: tuple[float, float], count: int) -> list[float]:
    low, high = bounds
    lines = [low, *(low + (high - low) * i / count for i in range(1, count)), high]
    if any(not isfinite(b - a) or b <= a for a, b in pairwise(lines)):
        raise ValueError("网格边界在浮点精度下必须有限且严格递增")
    return lines


def _values(
    geometry: LayerGeometry,
    xs: list[float],
    ys: list[float],
    base: Material,
    metal: Material,
    mode: Mode,
    sampling: Sampling | None,
    name: str,
):
    for j, (y0, y1) in enumerate(pairwise(ys)):
        for i, (x0, x1) in enumerate(pairwise(xs)):
            cell = box(x0, y0, x1, y1)
            try:
                yield cell_properties(cell, geometry.clip(cell), base, metal, mode, sampling)
            except (ValueError, ArithmeticError, RuntimeError, GEOSException, MemoryError) as error:
                raise ValueError(
                    f"层 {name!r}、单元 x={i}, y={j}，边界 ({x0}, {y0}, {x1}, {y1}) mm: {error}"
                ) from error


def _layers(config: Config, layouts: Layouts, mode: Mode) -> Iterator[LayerValues]:
    nx, ny = config.grid.counts.x, config.grid.counts.y
    xs = _lines(config.grid.bounds_mm.x, nx)
    ys = _lines(config.grid.bounds_mm.y, ny)
    top = 0.0
    for layer in config.stackup:
        bottom = top + layer.thickness_mm
        if not isfinite(bottom) or bottom <= top:
            raise ValueError(f"层 {layer.name!r} 的 Z 边界在浮点精度下必须有限且严格递增")
        base = config.materials[layer.base]
        if layer.metal is None:
            values = repeat(pure(base), nx * ny)
        else:
            try:
                geometry = layouts.layer_index(layer.sources)
            except (ValueError, RuntimeError, GEOSException) as error:
                raise ValueError(f"层 {layer.name!r}: {error}") from error
            values = _values(geometry, xs, ys, base, config.materials[layer.metal], mode, config.sampling, layer.name)
        yield layer.name, layer.thickness_mm, values
        top = bottom


def run(path: Path, mode: Mode) -> Path:
    path = path.resolve()
    config = read_config(path)
    if mode == Mode.VTN and config.sampling is None:
        raise ValueError("模式 3 需要 sampling.x 和 sampling.y")
    if config.output is None:
        case = path.parent.name if path.stem == "config" else path.stem
        output = (Path("out") / case / "rdleq" / "materialmap.json").resolve()
    else:
        output = (path.parent / config.output).resolve()
    if output.name.casefold() in (*PLOTS, PUBLISH_LOCK):
        raise ValueError(f"output 文件名 {output.name!r} 已由绘图结果使用")
    layouts = Layouts(path.parent, config.layout)
    inputs = {layouts.locate(source)[0] for layer in config.stackup for source in layer.sources}
    inputs.add(path)
    if config.layout is not None:
        inputs.add((path.parent / config.layout.gds).resolve())
    destinations = (output, *((output.parent / name).resolve() for name in PLOTS))
    if any(source.is_relative_to(destination) for source in inputs for destination in destinations):
        raise ValueError("输出产物路径与 YAML 或 GDS 输入重叠")
    write_artifacts(output, config.grid, _layers(config, layouts, mode), mode)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="将 GDSII 叠层等效为 MaterialMap 并输出热图和网格图")
    parser.add_argument("config", type=Path, help="YAML 配置路径")
    parser.add_argument(
        "--mode", required=True, type=int, choices=list(map(int, Mode)),
        help="1 VFM，2 几何 SPTRA，3 2DVTN，4 Wang 2024，5 PixET 2026",
    )
    args = parser.parse_args(argv)
    try:
        output = run(args.config, Mode(args.mode))
    except (ValueError, OSError, RuntimeError, MemoryError, yaml.YAMLError, GEOSException) as error:
        print(f"rdleq: {error}", file=sys.stderr)
        return 1
    print(output)
    return 0
