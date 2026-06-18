# BenchTester

固定并发、固定总请求数的命令行压测工具，支持 HTTP 接口和 LLM 接口（OpenAI 兼容 / Ollama / 自定义 JSON）。

## 1. 环境准备

```bash
conda env create -f environment.yml
conda activate benchtester
```

也可以直接使用：

```bash
conda run -n benchtester python -m benchtester run --config <你的配置文件>
```

## 2. 快速开始

HTTP 压测：

```bash
conda run -n benchtester python -m benchtester run --config examples/http_template.toml
```

配置连通性探测（只发 1 个请求，不跑完整压测）：

```bash
conda run -n benchtester python -m benchtester ping --config examples/http_template.toml
```

如果你使用打包后的二进制：

```bash
./dist/benchtester_mac_arm64 ping --config examples/http_template.toml
```

LLM 压测（通用模板：DeepSeek / Ollama 二选一）：

```bash
conda run -n benchtester python -m benchtester run --config examples/llm_template.toml
```

## 3. 配置说明

### 3.1 通用字段

- `run.concurrency`：并发级别。支持单值（如 `20`）和数组（如 `[1, 3, 5]`）。
	使用数组时会在一次运行中按并发级别逐档测试，并输出对比结果。
- `run.total_requests`：每个并发级别的总请求数。
- `run.timeout_seconds`：单请求超时时间（秒）。
- `run.retries`：失败重试次数。
- `run.pause_seconds_between_levels`：多并发级别场景下，每档结束后到下一档开始前的暂停时间（秒）。默认 `0`，例如填 `60` 表示每档间暂停 60 秒。
- `run.output_dir`：报告输出目录。
- `target.type`：`http` 或 `llm`。

### 3.2 HTTP 模式

`target.http` 常用字段：

- `method`
- `url`
- `headers`
- `body_type`（`json` / `form` / `raw`）
- `body`

### 3.3 LLM 模式

`target.llm` 常用字段：

- `mode`：`openai_compatible` / `ollama` / `custom_json`
- `url`
- `api_key`（可选，OpenAI 兼容接口常用）
- `model_name`
- `questions`：提问内容。支持两种形式：
	- 直接写字符串（固定问题）
	- CSV 文件路径（每行一个问题，运行时每次请求随机抽取）
- `stream`：是否流式
- `think`：Ollama 可选

说明：

- `questions` 是当前推荐字段。
- 历史字段 `content` 仍兼容，但建议迁移到 `questions`。
- 当 `questions` 指向 CSV 时，路径可使用相对配置文件的相对路径。

示例（CSV 随机问题池）：

```toml
[target.llm]
mode = "ollama"
url = "http://127.0.0.1:11434/api/generate"
model_name = "qwen3.5:4b"
questions = "llm_questions.csv"
stream = true
think = false
```

## 4. 运行时控制台输出

当 `run.concurrency` 是数组时，控制台会按并发级别实时输出：

- 每档开始：`[i/n] start concurrency=...`
- 每档结束：`[i/n] done concurrency=...; success_rate=...; rps=...`
- 如果配置了 `run.pause_seconds_between_levels` 且当前不是最后一档，会输出等待提示并暂停指定秒数。
- 每档结束后立即打印该档 Summary，不需要等全部并发结束。

## 5. 报告输出

每次运行都会在 `run.output_dir` 下创建目录：`run_YYYYMMDD_HHMMSS_mmm`

- `summary.json`：汇总指标
- `requests.csv`：请求级明细
- `report.html`：可视化报告

### 5.1 HTML 报告行为

- 顶部展示：`mode`、`levels`、`target`
- LLM 模式额外展示：`model`
- Summary 下方会显示指标说明：
	- HTTP：RPS 含义说明
	- LLM：RPS + TPS 含义说明
- 图表共 3 张：
	- Concurrency vs RPS
	- Concurrency vs Latency Percentiles (P90/P95/P99)
	- Concurrency vs Success Requests
- 图表点位使用自定义悬浮窗显示数值（非浏览器 `title`）

### 5.2 Request Details 行为

- 不展示 `concurrency` 列（并发信息通过 tab 区分）
- HTTP 模式：不展示 `ttft_ms` / `tps` / `tps_is_fallback` / `question`
- LLM 模式：展示 `question`（本次请求实际发送的问题）

## 6. 指标说明

- RPS：Requests Per Second，每秒完成请求数，反映整体吞吐。
- TPS：Tokens Per Second，每秒生成 token 数，反映模型生成速度。
- TTFT：Time To First Token，首 token 延迟（主要用于流式 LLM）。

## 7. 示例文件

- `examples/http_template.toml`
- `examples/llm_template.toml`
- `examples/llm_questions.csv`

## 8. 打包为二进制

目标：在其他机器上直接运行压测工具，不需要安装 Python 依赖。

### 8.1 一键打包

```bash
./scripts/build_binary.sh
```

打包完成后产物在：

- macOS arm64: `dist/benchtester_mac_arm64`
- macOS x86_64: `dist/benchtester_mac_x86_64`
- Linux arm64: `dist/benchtester_linux_arm64`
- Linux x86_64: `dist/benchtester_linux_x86_64`
- Windows arm64: `dist/benchtester_windows_arm64.exe`
- Windows x86_64: `dist/benchtester_windows_x86_64.exe`

### 8.2 手动打包（等价）

```bash
/opt/miniconda3/envs/benchtester/bin/python -m pip install pyinstaller
/opt/miniconda3/envs/benchtester/bin/python -m PyInstaller --onefile --name benchtester_mac_arm64 src/__main__.py
```

说明：推荐直接使用 `./scripts/build_binary.sh`，它会根据当前操作系统自动命名产物。
脚本会按以下优先级自动定位 Python：`PYTHON_BIN` -> 当前激活且非 `base` 的 conda 环境 -> `conda` 中名为 `benchtester` 的环境 -> 系统 `python3/python`。
如果你的 conda 环境名不是 `benchtester`，可以这样执行：`CONDA_ENV_NAME=your_env ./scripts/build_binary.sh`

### 8.3 二进制运行方式

```bash
./dist/benchtester_mac_arm64 run --config examples/http_template.toml
./dist/benchtester_mac_arm64 run --config examples/llm_template.toml
```

### 8.4 跨机器分发注意事项

- 二进制与操作系统和 CPU 架构绑定。
	例如在 macOS arm64 打出来的文件，不能直接在 Linux、Windows 或 macOS x86_64 上运行。
- 如果目标机器的系统不同，请在对应系统上重新打包一份。
- 配置文件、CSV 问题池文件需要一起分发，且相对路径关系保持一致。
