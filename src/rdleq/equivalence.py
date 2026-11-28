"""Dispatch the five conductivity models and conserve mass and heat capacity."""

from enum import IntEnum
from math import isfinite, sqrt

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from . import pixet, sptra, thermal_network
from .config import Material, Sampling
from .geometry import sample


class Mode(IntEnum):
    VFM = 1
    SPTRA = 2
    VTN = 3
    WANG = 4
    PIXET = 5


Properties = tuple[float, float, float, float, float]


def pure(material: Material) -> Properties:
    return (material.k_w_mk,) * 3 + (material.density_kg_m3, material.specific_heat_j_kgk)


def _wang(fraction: float, km: float, kb: float) -> float:
    side_fraction = sqrt(fraction)
    return (1 - side_fraction) * kb + side_fraction / ((1 - side_fraction) / kb + side_fraction / km)


def cell_properties(
    cell: Polygon,
    metal: BaseGeometry,
    base_material: Material,
    metal_material: Material,
    mode: Mode,
    sampling: Sampling | None,
) -> Properties:
    if metal.is_empty:
        return pure(base_material)
    if metal.equals(cell):
        return pure(metal_material)

    x0, y0, x1, y1 = cell.bounds
    width, height = x1 - x0, y1 - y0
    km, kb = metal_material.k_w_mk, base_material.k_w_mk
    if mode == Mode.VTN:
        if sampling is None:
            raise ValueError("模式 3 需要 sampling.x 和 sampling.y")
        mask = sample(metal, cell, sampling.x, sampling.y)
        count = int(mask.sum())
        if count == 0:
            return pure(base_material)
        if count == mask.size:
            return pure(metal_material)
        fraction = count / mask.size
        kx, ky = thermal_network.in_plane(mask, width, height, km, kb)
    else:
        fraction = min(1.0, metal.area / cell.area)
        if mode == Mode.SPTRA:
            kx, ky = sptra.in_plane(metal, cell.bounds, km, kb)
        elif mode == Mode.PIXET:
            kx, ky = pixet.in_plane(metal, width, height, fraction, km, kb)
        elif mode == Mode.WANG:
            kx = ky = _wang(fraction, km, kb)
        else:
            kx = ky = fraction * km + (1 - fraction) * kb

    kz = fraction * km + (1 - fraction) * kb
    metal_mass = fraction * metal_material.density_kg_m3
    base_mass = (1 - fraction) * base_material.density_kg_m3
    density = metal_mass + base_mass
    specific_heat = (
        (metal_mass / density) * metal_material.specific_heat_j_kgk
        + (base_mass / density) * base_material.specific_heat_j_kgk
    )
    values = kx, ky, kz, density, specific_heat
    if not all(isfinite(value) and value > 0 for value in values):
        raise ValueError("等效物性必须为有限正数")
    return values
