# 项目架构

## 系统边界

CLI 在本地 Python 3.13 环境中读取 YAML 和它引用的 GDSII 文件，输出每层每格的 MaterialMap 热物性及其图表。

## 模块职责

- `config` 读取 YAML 并验证配置、网格、叠层与材料引用。
- `geometry` 展开 GDSII 层级、阵列和路径，统一坐标单位，按叠层层合并并索引金属。`sweep` 在单元内沿多边形顶点坐标扫描金属实区。
- `equivalence` 调度五种模式，并计算密度及比热。几何 SPTRA、2DVTN 与 PixET 的计算各自实现。
- `materialmap` 流式写入物性五元组。`plotting` 逐层用同一批单元值绘制热图，并按共用网格绘制尺寸示意图。`artifacts` 暂存整组产物，成功后发布。

## 数据流与接口

### YAML 输入

以 [可运行样例](../examples/config.yaml) 为起点。YAML 中填写的相对路径以 YAML 所在目录为基准。

| 字段 | 约定 |
| --- | --- |
| `grid.bounds_mm.x`、`grid.bounds_mm.y` | 每轴给出有限、递增的 `[min, max]`，单位 mm。 |
| `grid.counts.x`、`grid.counts.y` | 每轴给出正整数。边界与格数决定均匀的等效单元，格宽和格高可不同。 |
| `layout` | 可选。提供共用的 `gds` 路径和可选的 `cell` 名称。 |
| `materials` | 以名称为键，每种材料提供正的 `k_w_mk`、`density_kg_m3` 与 `specific_heat_j_kgk`。 |
| `stackup` | 自顶向下排列，每层给出唯一 `name`、正 `thickness_mm` 和 `base` 材料名。 |
| `stackup[].metal`、`stackup[].sources` | 图形层同时给出金属材料名与非空来源列表。每个来源显式填写 `layer` 和 `datatype`，可填写自己的 `gds` 和 `cell`。纯基底层省略 `metal` 和 `sources`。 |
| `sampling.x`、`sampling.y` | 模式 3 必填，指定每个输出单元的中心点采样列数和行数，均为正整数。 |
| `output` | 可选。指定 MaterialMap 路径，图表写在同一目录下。省略时按下文的默认目录输出。 |

来源省略 `gds` 时使用 `layout.gds`，可用自己的 `cell` 覆盖 `layout.cell`。来源填写自己的 `gds` 时，cell 由该来源独立指定。省略了适用的 cell 时，GDS 必须只有一个顶层 cell。

迁移旧 YAML 时，将顶层 `bounds_mm` 移到 `grid.bounds_mm`，将 `grid_counts` 改为 `grid.counts`，并移除叠层中的 `type`。已有来源内的 `gds`、`cell` 可以继续使用，也可以将共用配置提到 `layout`。

### MaterialMap 输出

| 顶层字段 | 约定 |
| --- | --- |
| `format` | 固定为 `rdleq.materialmap.v1`。 |
| `properties` | 按列排列的 `["kx", "ky", "kz", "density", "specific_heat"]`。 |
| `grid` | 与输入 YAML 的 `grid` 同结构，适用于所有层。 |
| `layers` | 从顶到底排列。每层包含 `name`、`thickness_mm` 和 `values`。 |

每层的 `values` 包含 `nx × ny` 个物性五元组，保留计算的浮点精度。从 XY 网格左下角开始，X 最快变化，零基索引 `(i, j)` 对应 `values[j * nx + i]`。Z 以叠层顶面为 0，向下为正，各层边界由 `thickness_mm` 累计得到。

长度单位为 mm，热导率单位为 W/(m·K)，密度单位为 kg/m³，比热单位为 J/(kg·K)。

### 产物目录与图表

默认目录为调用目录下的 `out/<案例名>/rdleq/`。案例名取 YAML 文件名去掉扩展名，文件名为 `config.yaml` 或 `config.yml` 时取其所在目录名。

| 路径 | 内容 |
| --- | --- |
| `materialmap.json` | 每层每格的等效物性。 |
| `heatmaps/*.png` | 每个物理层一张图，按叠层顺序编号，同图横向排列 kx、ky、kz。各面板使用实际毫米坐标、等比例和该层三个方向共用的线性色标。单元按实际位置着色。 |
| `grids/cartesian-grid.png`、`.svg` | 共用的 XY 网格，按真实宽高比分别绘制总览和单元详图，标注格数、整体宽高与单元宽高。密网格的总览择取部分实际网格线，尺寸仍按完整网格计算。 |
| `index.html` | 本次运行的图表入口与 MaterialMap 链接。 |

一次成功运行更新这组产物。绘图目录为专用目录，重新运行时整体替换，因此图表与当前叠层对应。

## 架构约束

同一命令中的所有叠层共用一个 XY 计算域。每个单元的整个体积均参与等效。裁剪出来的金属占比用于矢量方法的密度与比热计算，2DVTN 使用自己的中心点采样占比。细节见[等效算法](decisions/equivalence.md)。
