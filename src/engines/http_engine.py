from __future__ import annotations

import time

import httpx

from src.config import HttpTargetConfig, RunConfig
from src.models import RequestRecord


class HttpEngine:
    MAX_RESPONSE_TEXT_CHARS = 2000

    def __init__(self, run_cfg: RunConfig, target_cfg: HttpTargetConfig) -> None:
        self.run_cfg = run_cfg
        self.target_cfg = target_cfg

    @classmethod
    def _truncate_response_text(cls, text: str) -> str:
        if len(text) <= cls.MAX_RESPONSE_TEXT_CHARS:
            return text
        return text[: cls.MAX_RESPONSE_TEXT_CHARS] + "...<truncated>"

    async def execute(self, request_id: int, client: httpx.AsyncClient) -> RequestRecord:
        last_error: Exception | None = None

        for attempt in range(self.run_cfg.retries + 1):
            started = time.perf_counter()
            try:
                kwargs = {
                    "method": self.target_cfg.method,
                    "url": self.target_cfg.url,
                    "headers": self.target_cfg.headers,
                }
                if self.target_cfg.body is not None:
                    if self.target_cfg.body_type == "json":
                        kwargs["json"] = self.target_cfg.body
                    elif self.target_cfg.body_type == "form":
                        kwargs["data"] = self.target_cfg.body
                    else:
                        kwargs["content"] = self.target_cfg.body

                response = await client.request(**kwargs)
                elapsed_ms = (time.perf_counter() - started) * 1000
                ok = 200 <= response.status_code < 400
                return RequestRecord(
                    request_id=request_id,
                    target_type="http",
                    ok=ok,
                    status_code=response.status_code,
                    latency_ms=elapsed_ms,
                    error_type=None if ok else "http_error",
                    error_message=None if ok else f"status={response.status_code}",
                    response_text=self._truncate_response_text(response.text),
                )
            except httpx.TimeoutException as exc:
                last_error = exc
                elapsed_ms = (time.perf_counter() - started) * 1000
                if attempt == self.run_cfg.retries:
                    return RequestRecord(
                        request_id=request_id,
                        target_type="http",
                        ok=False,
                        status_code=None,
                        latency_ms=elapsed_ms,
                        error_type="timeout",
                        error_message=str(exc),
                    )
            except httpx.HTTPError as exc:
                last_error = exc
                elapsed_ms = (time.perf_counter() - started) * 1000
                if attempt == self.run_cfg.retries:
                    return RequestRecord(
                        request_id=request_id,
                        target_type="http",
                        ok=False,
                        status_code=None,
                        latency_ms=elapsed_ms,
                        error_type="network_error",
                        error_message=str(exc),
                    )

        return RequestRecord(
            request_id=request_id,
            target_type="http",
            ok=False,
            status_code=None,
            latency_ms=0.0,
            error_type="unknown",
            error_message=str(last_error) if last_error else "unknown",
        )
