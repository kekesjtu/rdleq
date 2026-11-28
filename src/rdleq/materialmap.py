"""Stream an rdleq MaterialMap and publish it only after a successful run."""

import json
import os
from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile

from .config import Grid
from .equivalence import Properties


FORMAT = "rdleq.materialmap.v1"
PROPERTIES = ["kx", "ky", "kz", "density", "specific_heat"]
LayerValues = tuple[str, float, Iterable[Properties]]


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def write_materialmap(
    path: Path,
    grid: Grid,
    layers: Iterable[LayerValues],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent, prefix=".rdleq-",
            suffix=".tmp", delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            metadata = _json({"format": FORMAT, "properties": PROPERTIES, "grid": grid.model_dump()})
            stream.write(metadata[:-1] + ',"layers":[\n')
            for index, (name, thickness_mm, values) in enumerate(layers):
                if index:
                    stream.write(",\n")
                header = {"name": name, "thickness_mm": thickness_mm}
                stream.write("  " + _json(header)[:-1] + ',"values":[\n')
                for row, value in enumerate(values):
                    if row:
                        stream.write(",\n")
                    stream.write("    " + _json(value))
                stream.write("\n  ]}")
            stream.write("\n]}\n")
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
