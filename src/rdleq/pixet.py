"""Geometry descriptors and direction-aware conductivity from PixET §3."""

from heapq import heappop, heappush
from math import fsum, isfinite

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from .geometry import polygons, rings
from .sweep import scan_strips


def _rectangles(component: Polygon):
    xs, ys = set(), set()
    for ring in rings(component):
        for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
            if x0 != x1 and y0 != y1:
                raise ValueError("PixET 要求正交金属图形，发现非正交边")
            xs.add(x0)
            ys.add(y0)
    xs, ys = sorted(xs), sorted(ys)
    x_index = {x: i for i, x in enumerate(xs)}
    occupied = []
    for j, (_, _, intervals) in enumerate(scan_strips(component, 0, (ys[0], ys[-1]))):
        for left, right in intervals:
            occupied.extend((i, j) for i in range(x_index[left[0]], x_index[right[0]]))

    # IDs are ordered lexicographically by (xmin, ymin, xmax, ymax).
    occupied.sort()
    indices = {position: node for node, position in enumerate(occupied)}
    rectangles = [(xs[i], ys[j], xs[i + 1], ys[j + 1]) for i, j in occupied]
    graph = [[] for _ in occupied]
    for node, (i, j) in enumerate(occupied):
        for axis, neighbor in enumerate(((i + 1, j), (i, j + 1))):
            other = indices.get(neighbor)
            if other is None:
                continue
            a, b = rectangles[node], rectangles[other]
            distance = ((a[axis + 2] - a[axis]) + (b[axis + 2] - b[axis])) / 2
            shared_width = a[3 - axis] - a[1 - axis]
            resistance = distance / shared_width
            if isfinite(resistance) and resistance > 0:
                graph[node].append((other, resistance))
                graph[other].append((node, resistance))
    return rectangles, graph


def _shortest_trunk(graph, sources, targets, used):
    target = len(graph)
    best = {}
    queue = []

    def visit(node, cost, path):
        if node not in best or (cost, path) < best[node]:
            best[node] = cost, path
            heappush(queue, (cost, path, node))

    for node, resistance in sources.items():
        if node not in used:
            visit(node, resistance, (node,))
    while queue:
        cost, path, node = heappop(queue)
        if (cost, path) != best[node]:
            continue
        if node == target:
            return cost, path
        if node in targets:
            visit(target, cost + targets[node], path)
        for neighbor, resistance in graph[node]:
            if neighbor not in used:
                visit(neighbor, cost + resistance, (*path, neighbor))
    return None


def _inverse_trunk_resistances(rectangles, graph, bounds, axis):
    sources, targets = {}, {}
    for node, box in enumerate(rectangles):
        lo, hi = box[axis], box[axis + 2]
        half_resistance = ((hi - lo) / 2) / (box[3 - axis] - box[1 - axis])
        if not isfinite(half_resistance) or half_resistance <= 0:
            continue
        if lo == bounds[axis]:
            sources[node] = half_resistance
        if hi == bounds[axis + 2]:
            targets[node] = half_resistance
    used = set()
    while trunk := _shortest_trunk(graph, sources, targets, used):
        resistance, nodes = trunk
        used.update(nodes)
        yield 1 / resistance


def _participation(component: Polygon, fraction, width, height):
    rectangles, graph = _rectangles(component)
    bounds = component.bounds
    area = component.area
    for axis, cell_length in enumerate((width, height)):
        span = bounds[axis + 2] - bounds[axis]
        inverse_resistance = fsum(_inverse_trunk_resistances(rectangles, graph, bounds, axis))
        efficiency = span * (span / area) * inverse_resistance
        reach = (span / cell_length - fraction) / (1 - fraction) if fraction < 1 else 1.0
        yield reach * efficiency


def in_plane(metal: BaseGeometry, width: float, height: float, fraction: float, km: float, kb: float):
    series = 1 / (fraction / km + (1 - fraction) / kb)
    parallel = fraction * km + (1 - fraction) * kb
    parts = [[], []]
    for component in polygons(metal):
        component_fraction = component.area / (width * height)
        weight = component_fraction / fraction
        for axis, participation in enumerate(_participation(component, component_fraction, width, height)):
            parts[axis].append(weight * participation)
    return tuple(series + fsum(direction) * (parallel - series) for direction in parts)
