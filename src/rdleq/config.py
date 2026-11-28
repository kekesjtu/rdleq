"""Load and validate the YAML run configuration."""

from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, StringConstraints, model_validator
from yaml.constructor import ConstructorError


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Positive = Annotated[float, Field(gt=0)]
GdsNumber = Annotated[int, Field(ge=0, le=65535)]
GridCount = Annotated[int, Field(ge=1, le=1_000_000)]


class Model(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Material(Model):
    k_w_mk: Positive
    density_kg_m3: Positive
    specific_heat_j_kgk: Positive


class Bounds(Model):
    x: Annotated[tuple[float, float], Field(strict=False)]
    y: Annotated[tuple[float, float], Field(strict=False)]

    @model_validator(mode="after")
    def increasing(self):
        for axis in ("x", "y"):
            low, high = getattr(self, axis)
            if low >= high:
                raise ValueError(f"{axis} 下界必须小于上界")
        return self


class GridCounts(Model):
    x: GridCount
    y: GridCount


class Grid(Model):
    bounds_mm: Bounds
    counts: GridCounts


class Sampling(Model):
    x: PositiveInt
    y: PositiveInt


class Layout(Model):
    gds: Name
    cell: Name | None = None


class Source(Model):
    layer: GdsNumber
    datatype: GdsNumber
    gds: Name | None = None
    cell: Name | None = None


class Layer(Model):
    name: Name
    thickness_mm: Positive
    base: Name
    metal: Name | None = None
    sources: list[Source] = Field(default_factory=list)

    @model_validator(mode="after")
    def metal_and_sources(self):
        if (self.metal is None) != (not self.sources):
            raise ValueError("metal 和非空 sources 必须同时配置")
        return self


class Config(Model):
    grid: Grid
    layout: Layout | None = None
    materials: dict[Name, Material] = Field(min_length=1)
    stackup: list[Layer] = Field(min_length=1)
    sampling: Sampling | None = None
    output: Name | None = None

    @model_validator(mode="after")
    def layer_references(self):
        names = set()
        for layer in self.stackup:
            if layer.name in names:
                raise ValueError(f"叠层存在重复层名 {layer.name!r}")
            names.add(layer.name)
            for material in (layer.base, layer.metal):
                if material is not None and material not in self.materials:
                    raise ValueError(f"层 {layer.name!r} 引用了未定义材料 {material!r}")
        return self


class UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        self.flatten_mapping(node)
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ConstructorError(None, None, "配置键必须为字符串", key_node.start_mark)
            if key in mapping:
                raise ConstructorError(None, None, f"重复的配置键 {key!r}", key_node.start_mark)
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


def read_config(path: Path) -> Config:
    with path.open(encoding="utf-8-sig") as stream:
        data = yaml.load(stream, Loader=UniqueKeyLoader)
    if isinstance(data, dict) and {"bounds_mm", "grid_counts"}.intersection(data):
        raise ValueError(
            "旧版 YAML 请将顶层 bounds_mm 移到 grid.bounds_mm，"
            "将 grid_counts 改为 grid.counts，并移除叠层的 type 字段"
        )
    return Config.model_validate(data)
