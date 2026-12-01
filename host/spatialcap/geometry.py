"""Proposed electrode layouts in millimetres, never a board wiring approval."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Iterable

import numpy as np


@dataclass(frozen=True)
class Electrode:
    electrode_id: str
    position_mm: tuple[float, float, float]
    radius_mm: float = 20.0
    gpio: int | None = None
    group: str = "main"

    def __post_init__(self):
        if len(self.position_mm) != 3 or not all(math.isfinite(v) and abs(v) <= 1e6 for v in self.position_mm):
            raise ValueError("electrode position must be finite and within +/-1e6 model mm")
        if not math.isfinite(self.radius_mm) or not 0 < self.radius_mm <= 1e4:
            raise ValueError("electrode radius must be within (0,1e4]")
        if self.gpio is not None and self.gpio not in range(1, 15):
            raise ValueError("ESP32-S3 touch GPIO must be 1..14")

    @property
    def id(self) -> str:
        return self.electrode_id


@dataclass(frozen=True)
class Geometry:
    geometry_id: str
    electrodes: tuple[Electrode, ...]
    description: str = "Proposed synthetic layout; board pinout not verified"

    def __post_init__(self):
        if not 1 <= len(self.electrodes) <= 14:
            raise ValueError("a geometry must contain 1..14 electrodes")
        if len({e.electrode_id for e in self.electrodes}) != len(self.electrodes):
            raise ValueError("electrode IDs must be unique")
        gpios = [e.gpio for e in self.electrodes if e.gpio is not None]
        if len(set(gpios)) != len(gpios):
            raise ValueError("touch GPIOs must be unique")

    @property
    def positions(self) -> np.ndarray:
        return np.asarray([e.position_mm for e in self.electrodes], dtype=float)

    @property
    def radii(self) -> np.ndarray:
        return np.asarray([e.radius_mm for e in self.electrodes], dtype=float)

    @property
    def channel_count(self) -> int:
        return len(self.electrodes)

    @property
    def groups(self) -> tuple[str, ...]:
        return tuple(e.group for e in self.electrodes)

    def to_dict(self) -> dict:
        return {
            "schema_version": "0.1", "geometry_id": self.geometry_id,
            "units": "mm", "coordinate_system": "right-handed x east y north z up",
            "status": "proposed_not_measured", "board_pinout_verified": False,
            "description": self.description, "shield_gpio": None,
            "series_resistor_ohms": 510,
            "electrodes": [
                {"id": e.electrode_id, "gpio": e.gpio, "position_mm": list(e.position_mm),
                 "radius_mm": e.radius_mm, "group": e.group}
                for e in self.electrodes
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Geometry":
        if data.get("units", "mm") != "mm":
            raise ValueError("geometry coordinates must use millimetres")
        diameter = float(data.get("electrode_diameter_mm", 40.0))
        electrodes = tuple(Electrode(
            str(e["id"]), tuple(float(x) for x in e["position_mm"]),
            float(e.get("radius_mm", diameter / 2)), e.get("gpio"), str(e.get("group", "main"))
        ) for e in data["electrodes"])
        return cls(str(data["geometry_id"]), electrodes, str(data.get("description", "Imported layout")))

    @classmethod
    def load(cls, path: str | Path) -> "Geometry":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def _layout(name: str, positions: Iterable[tuple[float, float, float]],
            groups: Iterable[str] | None = None, radius: float = 20.0) -> Geometry:
    positions = tuple(positions)
    gpios = tuple(range(4, 11)) if len(positions) <= 7 else (1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14)
    group_values = tuple(groups) if groups is not None else ("main",) * len(positions)
    return Geometry(name, tuple(Electrode(f"E{i}", tuple(map(float, p)), radius, gpios[i], group_values[i])
                                for i, p in enumerate(positions)))


GEOMETRY_NAMES = ("field1", "field7", "linear7", "field3d", "opposed6", "tetra4", "dual10", "field13")


def geometry(name: str = "field7", *, separation_mm: float = 240.0) -> Geometry:
    """Construct a repeatable experimental geometry; dimensions do not imply detectability."""
    key = name.lower().replace("-", "").replace("_", "")
    if key in ("field1", "1"):
        return _layout("FIELD-1", [(0, 0, 0)])
    if key in ("field7", "field770mm", "7", "hex7"):
        ring = [(70 * math.cos(i * math.pi / 3), 70 * math.sin(i * math.pi / 3), 0) for i in range(6)]
        return _layout("FIELD-7-70mm", [(0, 0, 0)] + ring)
    if key in ("linear7", "line7", "linear"):
        return _layout("LINEAR-7", [(i * 35.0, 0, 0) for i in range(-3, 4)])
    if key in ("field3d", "field3d8", "3d", "rods8"):
        return _layout("FIELD-3D-8", [(x, y, z) for z in (0, 100) for x, y in ((-75, -75), (75, -75), (75, 75), (-75, 75))])
    if key in ("opposed6", "plates6"):
        return _layout("FIELD-3D-OPPOSED-6", [(-90, 0, 70), (90, 0, 70), (0, -90, 70), (0, 90, 70), (0, 0, 0), (0, 0, 140)])
    if key in ("tetra4", "tetra"):
        return _layout("FIELD-3D-TETRA-4", [(0, 0, 130), (-80, -45, 0), (80, -45, 0), (0, 90, 0)])
    if key in ("dual", "dual10", "fielddual"):
        if not math.isfinite(separation_mm) or separation_mm <= 0:
            raise ValueError("dual separation must be finite and positive")
        local = [(0, 0, 0), (-35, -35, 0), (35, -35, 0), (35, 35, 0), (-35, 35, 0)]
        positions = [(x + offset, y, z) for offset in (-separation_mm / 2, separation_mm / 2) for x, y, z in local]
        return _layout(f"FIELD-DUAL-10-{separation_mm:g}mm", positions, ["left"] * 5 + ["right"] * 5)
    if key in ("field13", "13", "dense13"):
        grid = [(x * 60, y * 60, 0) for y in (-1, 0, 1) for x in (-1.5, -0.5, 0.5, 1.5)]
        return _layout("FIELD-13", grid + [(180, 0, 0)], ["main"] * 12 + ["reference"], radius=17.5)
    raise ValueError(f"unknown geometry {name!r}; choose from {', '.join(GEOMETRY_NAMES)}")


def audit_pins(layout: Geometry, *, driven_shield: bool = False, allow_strap: bool = False) -> list[str]:
    """Return unresolved wiring checks; no result approves a physical board."""
    problems = []
    gpios = [e.gpio for e in layout.electrodes]
    if None in gpios:
        problems.append("one or more channels have no GPIO assignment")
    if 3 in gpios and not allow_strap:
        problems.append("GPIO3 is a strapping pin and has not been explicitly audited")
    if driven_shield and 14 in gpios:
        problems.append("GPIO14 cannot be both a sensing input and driven shield")
    if driven_shield and len(gpios) > (13 if allow_strap else 12):
        problems.append("shielded channel count exceeds audited pin budget")
    return problems
