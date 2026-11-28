from math import log, sqrt

import numpy as np
import pytest
from shapely import union_all
from shapely.affinity import affine_transform
from shapely.geometry import Polygon, box

from rdleq.config import Material, Sampling
from rdleq.equivalence import Mode, cell_properties, pure
from rdleq.geometry import sample
from rdleq.thermal_network import in_plane


BASE = Material(k_w_mk=1, density_kg_m3=2, specific_heat_j_kgk=3)
METAL = Material(k_w_mk=2, density_kg_m3=8, specific_heat_j_kgk=9)


def properties(mode, cell, metal):
    return cell_properties(cell, metal, BASE, METAL, mode, Sampling(x=8, y=8))


@pytest.mark.parametrize("mode", Mode)
def test_pure_phases(mode):
    cell = box(0, 0, 2, 1)
    assert properties(mode, cell, Polygon()) == pure(BASE)
    assert properties(mode, cell, cell) == pure(METAL)


@pytest.mark.parametrize("mode", (Mode.SPTRA, Mode.VTN, Mode.PIXET))
def test_spanning_stripe_in_rectangular_cell(mode):
    cell = box(0, 0, 4, 2)
    stripe = box(0, 0.5, 4, 1.5)
    assert properties(mode, cell, stripe) == pytest.approx((1.5, 4 / 3, 1.5, 5, 7.8))


def test_vfm_and_wang_use_area_and_different_in_plane_models():
    cell = box(0, 0, 4, 2)
    stripe = box(0, 0, 4, 1)
    assert properties(Mode.VFM, cell, stripe) == pytest.approx((1.5, 1.5, 1.5, 5, 7.8))
    side_fraction = sqrt(0.5)
    wang = 1 - side_fraction + (2 * side_fraction) / (2 - side_fraction)
    assert properties(Mode.WANG, cell, stripe) == pytest.approx((wang, wang, 1.5, 5, 7.8))


def test_geometric_sptra_sloped_edge_matches_log_integral():
    triangle = Polygon([(0, 0), (1, 0), (0, 1)])
    assert properties(Mode.SPTRA, box(0, 0, 1, 1), triangle)[:2] == pytest.approx((2 * log(2),) * 2)


def test_geometric_sptra_preserves_holes_and_gap_below_sampling_resolution():
    cell = box(0, 0, 1, 1)
    ring = cell.difference(box(0.25, 0.25, 0.75, 0.75))
    assert properties(Mode.SPTRA, cell, ring)[:2] == pytest.approx((5 / 3, 5 / 3))
    gap = 1e-5
    split = cell.difference(box(0.5, 0, 0.5 + gap, 1))
    assert properties(Mode.SPTRA, cell, split)[:2] == pytest.approx((2 / (1 + gap), 2 - gap))
    assert sample(split, cell, 32, 32).all()


def test_network_checkerboard_and_one_pixel_width():
    board = np.array([[True, False], [False, True]])
    assert in_plane(board, 1, 1, 2, 1) == pytest.approx((48 / 35, 48 / 35))
    assert in_plane(board[:, :1], 1, 2, 2, 1) == pytest.approx((1.5, 4 / 3))


def test_pixet_corner_only_contact_does_not_create_trunk():
    cell = box(0, 0, 4, 2)
    corner_contact = union_all([box(0, 0, 2, 1), box(2, 1, 4, 2)])
    # Each rectangle contributes as its own component, with r=1/2 and phi=1/4.
    expected = 4 / 3 + (1.5 - 4 / 3) / 3
    assert properties(Mode.PIXET, cell, corner_contact)[:2] == pytest.approx((expected, expected))


@pytest.mark.parametrize("mode", (Mode.SPTRA, Mode.PIXET))
def test_transposition_with_connected_shape_and_hole(mode):
    cell = box(0, 0, 4, 2)
    shape = union_all([box(0, 0, 3, 1.4), box(1, 1.4, 2, 2)]).difference(box(1.2, 0.2, 2, 1.1))
    kx, ky, *bulk = properties(mode, cell, shape)
    swap = [0, 1, 1, 0, 0, 0]
    transposed = properties(mode, affine_transform(cell, swap), affine_transform(shape, swap))
    assert transposed == pytest.approx((ky, kx, *bulk))
