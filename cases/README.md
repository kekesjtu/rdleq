# 案例

每个案例在 `cases/` 下使用一个独立文件夹。将 YAML 和它引用的全部 GDS 放在该文件夹内，YAML 用相对路径引用 GDS。MaterialMap 和图表写入项目的 `out/<案例名>/rdleq/`。

## PixET 示例

[`pixet-example/example.gds`](pixet-example/example.gds) 是 PixET 论文图 6(a)、(b) 及参考文献 [29] 引用的 GDS3D 示例。顶层 cell 为 `example`，GDS 用户单位为 μm。 [GDS3D `gds/example.gds`](https://github.com/trilomix/GDS3D/blob/master/gds/example.gds)

[`pixet-example/config.yaml`](pixet-example/config.yaml) 选取正交布线的 GDS 层 7、17、21，层 7 的图形较密，层 21 主要是大块金属。三层共用覆盖原版图的 8 × 8 网格。材料和 1 μm 层厚是比较算例的设定值。常规 2DVTN 每格采样 64 × 64，高采样对照将同一配置的 `sampling` 改为 512 × 512。

在项目根目录运行 `uv run rdleq cases/pixet-example/config.yaml --mode 1`，然后打开 `out/pixet-example/rdleq/index.html`。五种模式可共用该 YAML，每次成功运行发布该模式的 MaterialMap 和图表。
