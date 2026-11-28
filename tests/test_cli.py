import json
from math import isfinite, pi
from pathlib import Path
import subprocess
import sys

import gdstk
import pytest
import yaml

from rdleq.cli import main


PROJECT = Path(__file__).resolve().parents[1]


def config(path, x=(0, 1), y=(0, 1), nx=1, ny=1):
    return {
        "grid": {"bounds_mm": {"x": list(x), "y": list(y)}, "counts": {"x": nx, "y": ny}},
        "layout": {"gds": path.name},
        "materials": {
            "base": {"k_w_mk": 0.3, "density_kg_m3": 1850, "specific_heat_j_kgk": 1100},
            "metal": {"k_w_mk": 385, "density_kg_m3": 8960, "specific_heat_j_kgk": 385},
        },
        "stackup": [{
            "name": "RDL",
            "thickness_mm": 0.008,
            "base": "base",
            "metal": "metal",
            "sources": [{"layer": 7, "datatype": 3}],
        }],
        "output": "out/materialmap.json",
    }


def write_yaml(path, data):
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def read_materialmap(root, filename="out/materialmap.json"):
    return json.loads((root / filename).read_text(encoding="utf-8"))


@pytest.mark.parametrize("mode", range(1, 6))
def test_multilayer_example_cli(mode, tmp_path):
    data = yaml.safe_load((PROJECT / "examples/config.yaml").read_text(encoding="utf-8"))
    data["layout"]["gds"] = str(PROJECT / "examples" / data["layout"]["gds"])
    if mode != 3:
        data.pop("sampling")
    path = tmp_path / "config.yaml"
    write_yaml(path, data)
    result = subprocess.run(
        [sys.executable, "-m", "rdleq", str(path), "--mode", str(mode)],
        cwd=PROJECT, capture_output=True, encoding="utf-8", errors="replace",
    )
    assert result.returncode == 0, result.stderr
    materialmap = read_materialmap(tmp_path, "materialmap.json")
    assert set(materialmap) == {"format", "properties", "grid", "layers"}
    assert materialmap["format"] == "rdleq.materialmap.v1"
    assert materialmap["properties"] == ["kx", "ky", "kz", "density", "specific_heat"]
    assert materialmap["grid"] == data["grid"]
    layers = materialmap["layers"]
    assert [layer["name"] for layer in layers] == ["RDL1", "Via", "RDL2"]
    assert [layer["thickness_mm"] for layer in layers] == [0.008, 0.004, 0.008]
    for layer in layers:
        assert set(layer) == {"name", "thickness_mm", "values"}
        assert len(layer["values"]) == 4
        for cell in layer["values"]:
            assert len(cell) == 5
            assert all(isfinite(value) and value > 0 for value in cell)
    assert layers[1]["values"][0][2] == pytest.approx(7.994)
    assert layers[1]["values"][1:] == [[0.3, 0.3, 0.3, 1850, 1100]] * 3


def test_gds_units_hierarchy_array_paths_holes_and_order(tmp_path):
    gds = tmp_path / "layout.gds"
    lib = gdstk.Library(unit=1e-6, precision=1e-9)
    main_cell = lib.new_cell("MAIN")
    child = lib.new_cell("UNIT")
    child.add(gdstk.rectangle((0, 0), (1000, 1000), layer=7, datatype=3))
    main_cell.add(gdstk.Reference(child, (1000, 0), rotation=pi / 2, columns=1, rows=2, spacing=(0, -2000)))
    main_cell.add(gdstk.rectangle((100, 100), (800, 900), layer=7, datatype=3))
    main_cell.add(gdstk.FlexPath([(1000, 1500), (2000, 1500)], 500, simple_path=True, layer=7, datatype=3))
    outer = gdstk.rectangle((2000, 1000), (3000, 2000))
    hole = gdstk.rectangle((2250, 1250), (2750, 1750))
    main_cell.add(*gdstk.boolean(outer, hole, "not", layer=7, datatype=3))
    lib.write_gds(gds)
    data = config(gds, x=(0, 3), y=(0, 2), nx=3, ny=2)
    data["stackup"].append({"name": "Core", "thickness_mm": 0.012, "base": "base"})
    path = tmp_path / "config.yaml"
    write_yaml(path, data)
    assert main([str(path), "--mode", "5"]) == 0
    patterned, core = read_materialmap(tmp_path)["layers"]
    kz = [row[2] for row in patterned["values"]]
    assert kz == pytest.approx([385, 0.3, 385, 0.3, 192.65, 288.825])
    assert core["thickness_mm"] == 0.012
    assert core["values"] == [[0.3, 0.3, 0.3, 1850, 1100]] * 6


@pytest.mark.parametrize("mode,expected", [(2, 3.1296672504), (3, 3.74161326), (5, 73.8273657577)])
def test_near_spanning_trace_cli(tmp_path, mode, expected):
    gds = tmp_path / "case.gds"
    lib = gdstk.Library(unit=1e-3, precision=1e-9)
    lib.new_cell("TRACE").add(gdstk.rectangle((0.01, 0.4), (0.99, 0.6), layer=7, datatype=3))
    lib.write_gds(gds)
    data = config(gds)
    if mode == 3:
        data["sampling"] = {"x": 800, "y": 800}
    path = tmp_path / "case.yaml"
    write_yaml(path, data)
    assert main([str(path), "--mode", str(mode)]) == 0
    assert read_materialmap(tmp_path)["layers"][0]["values"][0][0] == pytest.approx(expected, abs=1e-6)


def test_invalid_pixet_geometry_reports_cell_and_preserves_output(tmp_path, capsys):
    gds = tmp_path / "diagonal.gds"
    lib = gdstk.Library(unit=1e-3, precision=1e-9)
    lib.new_cell("TRACE").add(gdstk.Polygon([(1, 0), (2, 0), (1, 1)], layer=7, datatype=3))
    lib.write_gds(gds)
    path = tmp_path / "config.yaml"
    write_yaml(path, config(gds, x=(0, 2), nx=2))
    assert main([str(path), "--mode", "2"]) == 0
    output = tmp_path / "out" / "materialmap.json"
    previous = output.read_bytes()
    assert main([str(path), "--mode", "5"]) == 1
    assert "层 'RDL'、单元 x=1, y=0" in capsys.readouterr().err
    assert output.read_bytes() == previous
    assert not list(output.parent.glob(".rdleq-*.tmp"))


def test_multiple_top_cells_and_missing_mode_3_sampling(tmp_path, capsys):
    gds = tmp_path / "multiple.gds"
    lib = gdstk.Library(unit=1e-3, precision=1e-9)
    for name, width in (("A", 0.5), ("B", 1)):
        lib.new_cell(name).add(gdstk.rectangle((0, 0), (width, 1), layer=7, datatype=3))
    lib.write_gds(gds)
    path = tmp_path / "config.yaml"
    data = config(gds)
    write_yaml(path, data)
    assert main([str(path), "--mode", "3"]) == 1
    assert "sampling.x" in capsys.readouterr().err
    assert main([str(path), "--mode", "1"]) == 1
    assert "A, B" in capsys.readouterr().err
    data["layout"]["cell"] = "A"
    data["stackup"][0]["sources"][0]["cell"] = "B"
    write_yaml(path, data)
    assert main([str(path), "--mode", "1"]) == 0
    assert read_materialmap(tmp_path)["layers"][0]["values"][0] == [385, 385, 385, 8960, 385]


def test_source_gds_uses_its_own_top_cell(tmp_path):
    gds = tmp_path / "other.gds"
    lib = gdstk.Library(unit=1e-3, precision=1e-9)
    lib.new_cell("OTHER").add(gdstk.rectangle((0, 0), (1, 1), layer=7, datatype=3))
    lib.write_gds(gds)
    data = config(gds)
    data["layout"] = {"gds": "default.gds", "cell": "DEFAULT"}
    data["stackup"][0]["sources"][0]["gds"] = gds.name
    path = tmp_path / "config.yaml"
    write_yaml(path, data)
    assert main([str(path), "--mode", "1"]) == 0
    assert read_materialmap(tmp_path)["layers"][0]["values"][0] == [385, 385, 385, 8960, 385]


def test_source_requires_explicit_datatype(tmp_path, capsys):
    data = config(tmp_path / "layout.gds")
    del data["stackup"][0]["sources"][0]["datatype"]
    path = tmp_path / "config.yaml"
    write_yaml(path, data)
    assert main([str(path), "--mode", "1"]) == 1
    assert "stackup.0.sources.0.datatype" in capsys.readouterr().err
