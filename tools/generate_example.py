"""Regenerate examples/layout.gds from a small Manhattan RDL stack."""

from datetime import datetime
from pathlib import Path

import gdstk


def main():
    library = gdstk.Library(name="RDLEQ", unit=1e-6, precision=1e-9)
    top = library.new_cell("RDL")
    finger = library.new_cell("FINGER")
    finger.add(gdstk.rectangle((0, 0), (1300, 200), layer=1))
    top.add(gdstk.Reference(finger, (200, 250), columns=2, rows=2, spacing=(2000, 1000)))
    top.add(gdstk.FlexPath([(700, 200), (700, 1800)], 200, simple_path=True, layer=2))
    top.add(gdstk.FlexPath([(3000, 400), (3000, 1750)], 180, simple_path=True, layer=2))
    outer = gdstk.rectangle((2200, 1000), (2800, 1800))
    inner = gdstk.rectangle((2350, 1150), (2650, 1650))
    top.add(*gdstk.boolean(outer, inner, "not", layer=2))
    top.add(gdstk.rectangle((600, 250), (800, 450), layer=10))
    root = Path(__file__).resolve().parents[1]
    library.write_gds(root / "examples" / "layout.gds", timestamp=datetime(2026, 1, 1))


if __name__ == "__main__":
    main()
