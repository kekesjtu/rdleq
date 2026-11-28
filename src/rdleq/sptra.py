"""Continuous series-parallel thermal resistance along straight sections."""

from math import fsum, isfinite, log, log1p

from shapely.geometry.base import BaseGeometry

from .sweep import scan_strips


def _mean_conductivity(first: float, last: float) -> float:
    # The normalized series resistance is affine across the strip.
    low, high = sorted((first, last))
    difference = high - low
    if difference == 0:
        return 1 / low
    ratio = difference / low
    integral = log1p(ratio) if isfinite(ratio) else log(high) - log(low)
    return integral / difference


def _direction(metal: BaseGeometry, bounds, axis: int, km: float, kb: float) -> float:
    transverse = (bounds[1 - axis], bounds[3 - axis])
    length = bounds[axis + 2] - bounds[axis]
    width = transverse[1] - transverse[0]

    def strip_contribution(low, high, intervals):
        def resistance(side):
            metal_length = fsum(right[side] - left[side] for left, right in intervals)
            fraction = min(1.0, max(0.0, metal_length / length))
            return fraction / km + (1 - fraction) / kb

        return ((high - low) / width) * _mean_conductivity(resistance(0), resistance(1))

    return fsum(strip_contribution(*strip) for strip in scan_strips(metal, axis, transverse))


def in_plane(metal: BaseGeometry, bounds, km: float, kb: float) -> tuple[float, float]:
    return _direction(metal, bounds, 0, km, kb), _direction(metal, bounds, 1, km, kb)
