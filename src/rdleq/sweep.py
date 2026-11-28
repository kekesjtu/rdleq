"""Sweep the rings of a unioned polygonal set between vertex coordinates."""

from collections import defaultdict
from dataclasses import dataclass

from shapely.geometry.base import BaseGeometry

from .geometry import polygons, rings


@dataclass(frozen=True)
class Edge:
    low: float
    high: float
    along_low: float
    along_high: float

    def at(self, transverse: float) -> float:
        if transverse == self.low:
            return self.along_low
        if transverse == self.high:
            return self.along_high
        fraction = (transverse - self.low) / (self.high - self.low)
        return self.along_low + fraction * (self.along_high - self.along_low)


def scan_strips(geometry: BaseGeometry, axis: int, bounds: tuple[float, float]):
    """Yield transverse bounds and paired crossings evaluated at both strip ends."""
    transverse = 1 - axis
    starts, ends = defaultdict(list), defaultdict(list)
    edges = []
    for polygon in polygons(geometry):
        for ring in rings(polygon):
            for a, b in zip(ring, ring[1:]):
                if a[transverse] == b[transverse]:
                    continue
                if a[transverse] > b[transverse]:
                    a, b = b, a
                starts[a[transverse]].append(len(edges))
                ends[b[transverse]].append(len(edges))
                edges.append(Edge(a[transverse], b[transverse], a[axis], b[axis]))

    events = sorted(set(bounds) | starts.keys() | ends.keys())
    active = set()
    for low, high in zip(events, events[1:]):
        active.difference_update(ends.get(low, ()))
        active.update(starts.get(low, ()))
        crossings = [(edges[index].at(low), edges[index].at(high)) for index in active]
        # Interior crossings cannot swap order inside a strip of valid unioned geometry.
        crossings.sort(key=lambda ends: (ends[0] / 2 + ends[1] / 2, ends))
        if len(crossings) % 2:
            raise ValueError("金属轮廓的扫描线交点未能成对")
        yield low, high, list(zip(crossings[::2], crossings[1::2]))
