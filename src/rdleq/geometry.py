"""GDSII polygon loading, indexing and cell geometry."""

from collections.abc import Iterator
from pathlib import Path

import gdstk
import numpy as np
from shapely import STRtree, intersects_xy, make_valid, union_all
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from .config import Layout, Source


def polygons(geometry: BaseGeometry) -> Iterator[Polygon]:
    if geometry.is_empty:
        return
    if geometry.geom_type == "Polygon":
        yield geometry
    elif geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        for part in geometry.geoms:
            yield from polygons(part)


def rings(polygon: Polygon):
    yield polygon.exterior.coords
    for hole in polygon.interiors:
        yield hole.coords


class Layouts:
    def __init__(self, directory: Path, default: Layout | None):
        self.directory = directory
        self.default = default
        self.libraries = {}
        self.sources = {}

    def locate(self, source: Source) -> tuple[Path, str | None]:
        if source.gds is not None:
            return (self.directory / source.gds).resolve(), source.cell
        if self.default is None:
            raise ValueError("GDS 来源必须指定 gds 或配置 layout.gds")
        return (self.directory / self.default.gds).resolve(), source.cell or self.default.cell

    def layer_index(self, sources: list[Source]) -> "LayerGeometry":
        return LayerGeometry(union_all([self._source(source) for source in sources]))

    def _source(self, source: Source) -> BaseGeometry:
        path, cell_name = self.locate(source)
        key = (path, cell_name, source.layer, source.datatype)
        if key in self.sources:
            return self.sources[key]
        if path not in self.libraries:
            if not path.is_file():
                raise ValueError(f"找不到 GDS 文件 {path}")
            try:
                self.libraries[path] = gdstk.read_gds(str(path))
            except (OSError, RuntimeError) as error:
                raise ValueError(f"无法读取 GDS 文件 {path}: {error}") from error
        library = self.libraries[path]
        if cell_name is None:
            cells = library.top_level()
            if len(cells) != 1:
                names = ", ".join(sorted(cell.name for cell in cells))
                raise ValueError(f"{path} 需要指定 cell，顶层 cell 为 {names or '空'}")
            cell = cells[0]
        else:
            cell = next((item for item in library.cells if item.name == cell_name), None)
            if cell is None:
                raise ValueError(f"{path} 中找不到 cell {cell_name!r}")
        shapes = cell.get_polygons(
            apply_repetitions=True, include_paths=True, layer=source.layer, datatype=source.datatype
        )
        scale_mm = library.unit * 1000
        database_unit_mm = library.precision * 1000
        area_parts = []
        for shape in shapes:
            points = shape.points * scale_mm
            # Recover coordinates on the original DBU after floating-point reference transforms.
            nearest = np.rint(points / database_unit_mm) * database_unit_mm
            magnitude = np.maximum(np.abs(points).max(axis=0), np.ptp(points, axis=0).max())
            tolerance = np.minimum(8 * np.spacing(magnitude), database_unit_mm / 1024)
            points = np.where(np.abs(nearest - points) <= tolerance, nearest, points)
            polygon = Polygon(points)
            if not polygon.is_valid:
                # GDS boundaries can encode holes with a doubled-back bridge.
                polygon = make_valid(polygon)
            area_parts.extend(polygons(polygon))
        if not area_parts:
            raise ValueError(
                f"{path}, cell {cell.name!r}, layer/datatype {source.layer}/{source.datatype} 无金属面"
            )
        self.sources[key] = union_all(area_parts)
        return self.sources[key]


class LayerGeometry:
    def __init__(self, geometry: BaseGeometry):
        self.tree = STRtree(list(polygons(geometry)))

    def clip(self, cell: Polygon) -> BaseGeometry:
        indices = self.tree.query(cell, predicate="intersects")
        pieces = [part for index in indices for part in polygons(self.tree.geometries[index].intersection(cell))]
        if len(pieces) == 1:
            return pieces[0]
        return union_all(pieces)


def sample(geometry: BaseGeometry, cell: Polygon, nx: int, ny: int) -> np.ndarray:
    x0, y0, x1, y1 = cell.bounds
    xs = x0 + (np.arange(nx) + 0.5) * ((x1 - x0) / nx)
    ys = y0 + (np.arange(ny) + 0.5) * ((y1 - y0) / ny)
    return intersects_xy(geometry, xs[None, :], ys[:, None])
