from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib


@dataclass(slots=True)
class RunConfig:
    concurrency_levels: list[int]
    total_requests: int
    timeout_seconds: float = 30.0
    retries: int = 0
    pause_seconds_between_levels: float = 0.0
    output_dir: str = "reports"

    @property
    def concurrency(self) -> int:
        return self.concurrency_levels[0]


@dataclass(slots=True)
class HttpTargetConfig:
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body_type: str = "json"
    body: Any = None


@dataclass(slots=True)
class LlmTargetConfig:
    mode: str
    url: str
    model_name: Optional[str] = None
    prompt_pool: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    stream: bool = False
    think: Optional[bool] = None
    request_body: dict[str, Any] = field(default_factory=dict)
    response_text_path: str = "choices[0].message.content"
    response_tokens_path: Optional[str] = "usage.completion_tokens"


@dataclass(slots=True)
class TargetConfig:
    type: str
    http: Optional[HttpTargetConfig] = None
    llm: Optional[LlmTargetConfig] = None


@dataclass(slots=True)
class BenchConfig:
    run: RunConfig
    target: TargetConfig


def _require_int(value: Any, field_name: str, minimum: int = 1) -> int:
    if not isinstance(value, int) or value < minimum:
        raise ValueError(f"{field_name} must be an integer >= {minimum}")
    return value


def _require_float(value: Any, field_name: str, minimum: float = 0.0) -> float:
    if not isinstance(value, (int, float)) or float(value) < minimum:
        raise ValueError(f"{field_name} must be a number >= {minimum}")
    return float(value)


def _require_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _optional_bool(value: Any, field_name: str) -> Optional[bool]:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise ValueError(f"{field_name} must be a boolean")
    return value


def _parse_concurrency_levels(value: Any, field_name: str) -> list[int]:
    if isinstance(value, int):
        return [_require_int(value, field_name, 1)]

    if isinstance(value, list) and value:
        levels: list[int] = []
        for idx, item in enumerate(value):
            levels.append(_require_int(item, f"{field_name}[{idx}]", 1))
        return levels

    raise ValueError(f"{field_name} must be an integer >= 1 or a non-empty integer array")


def _load_prompt_pool_from_csv(csv_path: Path) -> list[str]:
    prompts: list[str] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            # A question can contain unquoted commas (for example JSON snippets).
            # Re-join the parsed row to preserve whole-line content.
            prompt = ",".join(row).strip()
            if prompt:
                prompts.append(prompt)
    return prompts


def load_config(path: Path) -> BenchConfig:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))

    run_raw = raw.get("run")
    if not isinstance(run_raw, dict):
        raise ValueError("missing [run] section")

    run = RunConfig(
        concurrency_levels=_parse_concurrency_levels(run_raw.get("concurrency"), "run.concurrency"),
        total_requests=_require_int(run_raw.get("total_requests"), "run.total_requests", 1),
        timeout_seconds=_require_float(run_raw.get("timeout_seconds", 30), "run.timeout_seconds", 0.1),
        retries=_require_int(run_raw.get("retries", 0), "run.retries", 0),
        pause_seconds_between_levels=_require_float(
            run_raw.get("pause_seconds_between_levels", 0),
            "run.pause_seconds_between_levels",
            0.0,
        ),
        output_dir=str(run_raw.get("output_dir", "reports")),
    )

    target_raw = raw.get("target")
    if not isinstance(target_raw, dict):
        raise ValueError("missing [target] section")

    target_type = _require_str(target_raw.get("type"), "target.type").lower()
    if target_type not in {"http", "llm"}:
        raise ValueError("target.type must be 'http' or 'llm'")

    if target_type == "http":
        http_raw = target_raw.get("http")
        if not isinstance(http_raw, dict):
            raise ValueError("missing [target.http] for target.type=http")
        http_cfg = HttpTargetConfig(
            method=_require_str(http_raw.get("method", "GET"), "target.http.method").upper(),
            url=_require_str(http_raw.get("url"), "target.http.url"),
            headers=dict(http_raw.get("headers", {})),
            body_type=str(http_raw.get("body_type", "json")).lower(),
            body=http_raw.get("body"),
        )
        return BenchConfig(run=run, target=TargetConfig(type="http", http=http_cfg))

    llm_raw = target_raw.get("llm")
    if not isinstance(llm_raw, dict):
        raise ValueError("missing [target.llm] for target.type=llm")

    llm_mode = _require_str(llm_raw.get("mode"), "target.llm.mode").lower()
    if llm_mode not in {"openai_compatible", "custom_json", "ollama"}:
        raise ValueError("target.llm.mode must be 'openai_compatible', 'custom_json', or 'ollama'")


    # 兼容新格式：api_key、model_name、questions 作为独立参数

    headers = dict(llm_raw.get("headers", {}))
    api_key = llm_raw.get("api_key")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
        if "Content-Type" not in headers:
            headers["Content-Type"] = "application/json"

    # 构造 body，兼容 openai/ollama
    request_body = {}
    model_name = llm_raw.get("model_name")
    questions = llm_raw.get("questions", llm_raw.get("content"))
    prompt_pool: list[str] = []
    if isinstance(questions, str) and questions.strip().lower().endswith(".csv"):
        prompt_csv_path = Path(questions)
        if not prompt_csv_path.is_absolute():
            prompt_csv_path = path.parent / prompt_csv_path
        prompt_csv_path = prompt_csv_path.resolve()
        if not prompt_csv_path.exists():
            raise ValueError(f"target.llm.questions csv file not found: {prompt_csv_path}")
        prompt_pool = _load_prompt_pool_from_csv(prompt_csv_path)
        if not prompt_pool:
            raise ValueError(f"target.llm.questions csv is empty: {prompt_csv_path}")
        # 先放入一个默认值，运行时会由引擎按请求随机替换。
        questions = prompt_pool[0]
    if llm_mode == "ollama":
        if model_name:
            request_body["model"] = model_name
        if questions:
            request_body["prompt"] = questions
        # 支持 options 字段（可选）
        options = llm_raw.get("options")
        if options:
            request_body["options"] = options
    else:
        if model_name:
            request_body["model"] = model_name
        if questions:
            request_body["messages"] = [{"role": "user", "content": questions}]

    llm_cfg = LlmTargetConfig(
        mode=llm_mode,
        url=_require_str(llm_raw.get("url"), "target.llm.url"),
        model_name=model_name if isinstance(model_name, str) and model_name.strip() else None,
        prompt_pool=prompt_pool,
        headers=headers,
        stream=bool(llm_raw.get("stream", False)),
        think=_optional_bool(llm_raw.get("think"), "target.llm.think"),
        request_body=request_body,
        response_text_path=str(llm_raw.get("response_text_path", "response" if llm_mode == "ollama" else "choices[0].message.content")),
        response_tokens_path=llm_raw.get("response_tokens_path", "eval_count" if llm_mode == "ollama" else "usage.completion_tokens"),
    )

    if llm_mode == "ollama":
        if "response_text_path" not in llm_raw:
            llm_cfg.response_text_path = "response"
        if "response_tokens_path" not in llm_raw:
            llm_cfg.response_tokens_path = "eval_count"

    return BenchConfig(run=run, target=TargetConfig(type="llm", llm=llm_cfg))
