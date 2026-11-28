# RDL 热物性等效 CLI

`rdleq` 将 GDSII 中的 RDL 金属图形按叠层和均匀网格等效为热导率、密度和比热，并导出 `rdleq.materialmap.v1` JSON、逐层热导率热图和网格尺寸示意图。

## 快速开始

需要 Python 3.13 和 `uv`。以下命令在项目根目录运行。

| 操作 | 命令 |
| --- | --- |
| 准备环境 | `uv sync --locked` |
| 运行样例 | `uv run rdleq examples/config.yaml --mode 2` |
| 查看模式 | `uv run rdleq --help` |
| 构建 | `uv build --out-dir release` |
| 测试 | `uv run python -m pytest` |

样例产物位于 `out/example/rdleq/`。打开其中的 `index.html` 浏览网格尺寸、各层的 kx、ky、kz 热图，或下载 `materialmap.json`。配置和目录约定见[数据接口](docs/architecture.md#数据流与接口)。

如果 Windows 上的 `uv` 全局缓存不可写，可设置 `$env:UV_CACHE_DIR = Join-Path (Get-Location).Path 'tmp/uv-cache'` 后再运行。

## 项目结构

`src/rdleq/` 存放 CLI、几何处理与等效算法，`tests/` 存放数值与端到端测试，`tools/` 存放样例生成工具，`examples/` 提供可运行的多层 GDSII 和 YAML。[`cases/`](cases/README.md) 存放 PixET 论文引用的原始版图，[`docs/reference/`](docs/reference/README.md) 收录论文和铜条算例。

## 文档

[协作规范](AGENTS.md) · [项目文档索引](docs/README.md)
