from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable

import httpx

from src.config import BenchConfig
from src.metrics import summarize
from src.models import RequestRecord

EngineCallable = Callable[[int, httpx.AsyncClient], Awaitable[RequestRecord]]


async def run_benchmark(config: BenchConfig, engine: EngineCallable, concurrency: int | None = None) -> dict:
    run_cfg = config.run
    current_concurrency = concurrency or run_cfg.concurrency
    next_id = 1
    lock = asyncio.Lock()
    records: list[RequestRecord] = []

    timeout = httpx.Timeout(run_cfg.timeout_seconds)
    limits = httpx.Limits(max_connections=current_concurrency * 2, max_keepalive_connections=current_concurrency)

    async with httpx.AsyncClient(timeout=timeout, limits=limits) as client:

        async def worker() -> None:
            nonlocal next_id
            while True:
                async with lock:
                    if next_id > run_cfg.total_requests:
                        return
                    request_id = next_id
                    next_id += 1

                record = await engine(request_id, client)
                records.append(record)

        started = time.perf_counter()
        await asyncio.gather(*(worker() for _ in range(current_concurrency)))
        elapsed = time.perf_counter() - started

    return summarize(records, elapsed)
