from __future__ import annotations

import json
import random
import time

import httpx

from src.config import LlmTargetConfig, RunConfig
from src.models import RequestRecord
from src.utils.json_path import get_by_path


class LlmEngine:
    MAX_RESPONSE_TEXT_CHARS = 2000

    def __init__(self, run_cfg: RunConfig, target_cfg: LlmTargetConfig) -> None:
        self.run_cfg = run_cfg
        self.target_cfg = target_cfg

    @classmethod
    def _truncate_response_text(cls, text: str) -> str:
        if len(text) <= cls.MAX_RESPONSE_TEXT_CHARS:
            return text
        return text[: cls.MAX_RESPONSE_TEXT_CHARS] + "...<truncated>"

    async def execute(self, request_id: int, client: httpx.AsyncClient) -> RequestRecord:
        if self.target_cfg.mode == "openai_compatible" and self.target_cfg.stream:
            return await self._execute_openai_stream(request_id, client)
        if self.target_cfg.mode == "ollama" and self.target_cfg.stream:
            return await self._execute_ollama_stream(request_id, client)
        return await self._execute_non_stream(request_id, client)

    async def _execute_non_stream(self, request_id: int, client: httpx.AsyncClient) -> RequestRecord:
        request_payload, question = self._build_request_body_and_question()
        last_error: Exception | None = None

        for attempt in range(self.run_cfg.retries + 1):
            started = time.perf_counter()
            try:
                response = await client.post(
                    self.target_cfg.url,
                    headers=self.target_cfg.headers,
                    json=request_payload,
                )
                elapsed_ms = (time.perf_counter() - started) * 1000

                if response.status_code >= 400:
                    return RequestRecord(
                        request_id=request_id,
                        target_type="llm",
                        ok=False,
                        status_code=response.status_code,
                        latency_ms=elapsed_ms,
                        error_type="http_error",
                        error_message=f"status={response.status_code}",
                        question=question,
                    )

                payload = response.json()
                text = get_by_path(payload, self.target_cfg.response_text_path, default="")
                response_text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
                tokens = None
                if self.target_cfg.response_tokens_path:
                    tokens = get_by_path(payload, self.target_cfg.response_tokens_path, default=None)

                tps = None
                tps_is_fallback = False
                if elapsed_ms > 0:
                    if isinstance(tokens, (int, float)) and tokens > 0:
                        tps = float(tokens) / (elapsed_ms / 1000)
                    elif isinstance(text, str) and text:
                        tps = float(len(text)) / (elapsed_ms / 1000)
                        tps_is_fallback = True

                return RequestRecord(
                    request_id=request_id,
                    target_type="llm",
                    ok=True,
                    status_code=response.status_code,
                    latency_ms=elapsed_ms,
                    tps=tps,
                    tps_is_fallback=tps_is_fallback,
                    question=question,
                    response_text=self._truncate_response_text(response_text),
                )
            except (httpx.TimeoutException, httpx.HTTPError, json.JSONDecodeError) as exc:
                last_error = exc
                elapsed_ms = (time.perf_counter() - started) * 1000
                if attempt == self.run_cfg.retries:
                    return RequestRecord(
                        request_id=request_id,
                        target_type="llm",
                        ok=False,
                        status_code=None,
                        latency_ms=elapsed_ms,
                        error_type=self._error_type(exc),
                        error_message=str(exc),
                        question=question,
                    )

        return RequestRecord(
            request_id=request_id,
            target_type="llm",
            ok=False,
            status_code=None,
            latency_ms=0.0,
            error_type="unknown",
            error_message=str(last_error) if last_error else "unknown",
            question=question,
        )

    async def _execute_openai_stream(self, request_id: int, client: httpx.AsyncClient) -> RequestRecord:
        request_payload, question = self._build_request_body_and_question()
        started = time.perf_counter()
        first_token_at: float | None = None
        output_chars = 0
        response_parts: list[str] = []

        try:
            async with client.stream(
                "POST",
                self.target_cfg.url,
                headers=self.target_cfg.headers,
                json=request_payload,
            ) as response:
                if response.status_code >= 400:
                    elapsed_ms = (time.perf_counter() - started) * 1000
                    return RequestRecord(
                        request_id=request_id,
                        target_type="llm",
                        ok=False,
                        status_code=response.status_code,
                        latency_ms=elapsed_ms,
                        error_type="http_error",
                        error_message=f"status={response.status_code}",
                        question=question,
                    )

                async for line in response.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue

                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break

                    try:
                        chunk = json.loads(payload)
                    except json.JSONDecodeError:
                        continue

                    token_text = get_by_path(chunk, "choices[0].delta.content", default="")
                    if isinstance(token_text, str) and token_text:
                        output_chars += len(token_text)
                        response_parts.append(token_text)
                        if first_token_at is None:
                            first_token_at = time.perf_counter()

            ended = time.perf_counter()
            elapsed_ms = (ended - started) * 1000
            ttft_ms = (first_token_at - started) * 1000 if first_token_at else None
            generation_seconds = (ended - first_token_at) if first_token_at else 0.0
            tps = None
            if generation_seconds > 0 and output_chars > 0:
                tps = output_chars / generation_seconds

            return RequestRecord(
                request_id=request_id,
                target_type="llm",
                ok=True,
                status_code=200,
                latency_ms=elapsed_ms,
                ttft_ms=ttft_ms,
                tps=tps,
                tps_is_fallback=True,
                question=question,
                response_text=self._truncate_response_text("".join(response_parts)),
            )
        except (httpx.TimeoutException, httpx.HTTPError) as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000
            return RequestRecord(
                request_id=request_id,
                target_type="llm",
                ok=False,
                status_code=None,
                latency_ms=elapsed_ms,
                error_type=self._error_type(exc),
                error_message=str(exc),
                question=question,
            )

    async def _execute_ollama_stream(self, request_id: int, client: httpx.AsyncClient) -> RequestRecord:
        request_payload, question = self._build_request_body_and_question()
        started = time.perf_counter()
        first_token_at: float | None = None
        output_chars = 0
        eval_count: int | None = None
        response_parts: list[str] = []

        try:
            async with client.stream(
                "POST",
                self.target_cfg.url,
                headers=self.target_cfg.headers,
                json=request_payload,
            ) as response:
                if response.status_code >= 400:
                    elapsed_ms = (time.perf_counter() - started) * 1000
                    return RequestRecord(
                        request_id=request_id,
                        target_type="llm",
                        ok=False,
                        status_code=response.status_code,
                        latency_ms=elapsed_ms,
                        error_type="http_error",
                        error_message=f"status={response.status_code}",
                        question=question,
                    )

                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    token_text = get_by_path(chunk, "response", default="")
                    thinking_text = get_by_path(chunk, "thinking", default="")
                    emitted_text = ""
                    if isinstance(token_text, str):
                        emitted_text += token_text
                    if isinstance(thinking_text, str):
                        emitted_text += thinking_text

                    if emitted_text:
                        output_chars += len(emitted_text)
                        response_parts.append(emitted_text)
                        if first_token_at is None:
                            first_token_at = time.perf_counter()

                    maybe_eval_count = get_by_path(chunk, "eval_count", default=None)
                    if isinstance(maybe_eval_count, int):
                        eval_count = maybe_eval_count

            ended = time.perf_counter()
            elapsed_ms = (ended - started) * 1000
            ttft_ms = (first_token_at - started) * 1000 if first_token_at else None
            generation_seconds = (ended - first_token_at) if first_token_at else 0.0

            tps = None
            tps_is_fallback = False
            if generation_seconds > 0:
                if isinstance(eval_count, int) and eval_count > 0:
                    tps = eval_count / generation_seconds
                elif output_chars > 0:
                    tps = output_chars / generation_seconds
                    tps_is_fallback = True

            return RequestRecord(
                request_id=request_id,
                target_type="llm",
                ok=True,
                status_code=200,
                latency_ms=elapsed_ms,
                ttft_ms=ttft_ms,
                tps=tps,
                tps_is_fallback=tps_is_fallback,
                question=question,
                response_text=self._truncate_response_text("".join(response_parts)),
            )
        except (httpx.TimeoutException, httpx.HTTPError) as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000
            return RequestRecord(
                request_id=request_id,
                target_type="llm",
                ok=False,
                status_code=None,
                latency_ms=elapsed_ms,
                error_type=self._error_type(exc),
                error_message=str(exc),
                question=question,
            )

    @staticmethod
    def _error_type(exc: Exception) -> str:
        if isinstance(exc, httpx.TimeoutException):
            return "timeout"
        if isinstance(exc, json.JSONDecodeError):
            return "parse_error"
        return "network_error"

    def _pick_prompt(self) -> str | None:
        if not self.target_cfg.prompt_pool:
            return None
        return random.choice(self.target_cfg.prompt_pool)

    def _extract_question_from_payload(self, payload: dict) -> str | None:
        if self.target_cfg.mode == "ollama":
            question = payload.get("prompt")
            return question if isinstance(question, str) and question else None

        messages = payload.get("messages")
        if isinstance(messages, list) and messages and isinstance(messages[0], dict):
            question = messages[0].get("content")
            return question if isinstance(question, str) and question else None
        return None

    def _build_request_body_and_question(self) -> tuple[dict, str | None]:
        payload = dict(self.target_cfg.request_body)
        prompt = self._pick_prompt()
        if isinstance(prompt, str) and prompt:
            if self.target_cfg.mode == "ollama":
                payload["prompt"] = prompt
            else:
                payload["messages"] = [{"role": "user", "content": prompt}]
        if self.target_cfg.mode == "openai_compatible":
            payload["stream"] = self.target_cfg.stream
        if self.target_cfg.mode == "ollama":
            payload["stream"] = self.target_cfg.stream
            if self.target_cfg.think is not None:
                payload["think"] = self.target_cfg.think
        return payload, self._extract_question_from_payload(payload)
