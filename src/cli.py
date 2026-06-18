from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
import sys
import time

import httpx
import typer

from src.config import load_config
from src.core.runner import run_benchmark
from src.engines.http_engine import HttpEngine
from src.engines.llm_engine import LlmEngine
from src.models import RequestRecord
from src.reporters.console import print_comparison, print_summary
from src.reporters.files import write_reports

app = typer.Typer(help="BenchTester: fixed-concurrency load testing for HTTP and LLM APIs")


@app.callback()
def main() -> None:
    """CLI root callback to keep command-group behavior."""
    return None


def _build_engine(bench_cfg) -> HttpEngine | LlmEngine:
    if bench_cfg.target.type == "http":
        if bench_cfg.target.http is None:
            raise typer.BadParameter("target.http is required when target.type=http")
        return HttpEngine(bench_cfg.run, bench_cfg.target.http)

    if bench_cfg.target.llm is None:
        raise typer.BadParameter("target.llm is required when target.type=llm")
    return LlmEngine(bench_cfg.run, bench_cfg.target.llm)


async def _ping_once(bench_cfg) -> RequestRecord:
    engine = _build_engine(bench_cfg)
    timeout = httpx.Timeout(bench_cfg.run.timeout_seconds)
    limits = httpx.Limits(max_connections=2, max_keepalive_connections=1)

    async with httpx.AsyncClient(timeout=timeout, limits=limits) as client:
        return await engine.execute(1, client)


@app.command()
def run(config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True)) -> None:
    """Run benchmark from a TOML config file."""
    bench_cfg = load_config(config)
    engine = _build_engine(bench_cfg)

    run_summaries: list[dict] = []
    all_records: list[dict] = []
    total_levels = len(bench_cfg.run.concurrency_levels)

    for idx, concurrency in enumerate(bench_cfg.run.concurrency_levels, start=1):
        started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        typer.echo(f"[{idx}/{total_levels}] start concurrency={concurrency} at {started_at}")
        sys.stdout.flush()
        summary = asyncio.run(run_benchmark(bench_cfg, engine.execute, concurrency=concurrency))
        summary["concurrency"] = concurrency

        for row in summary.get("records", []):
            row["concurrency"] = concurrency
            all_records.append(row)

        run_summaries.append(summary)
        print_summary(summary)
        typer.echo(
            f"[{idx}/{total_levels}] done concurrency={concurrency}; "
            f"success_rate={summary['success_rate'] * 100:.2f}%; rps={summary['rps']:.2f}"
        )
        sys.stdout.flush()

        pause_seconds = bench_cfg.run.pause_seconds_between_levels
        if idx < total_levels and pause_seconds > 0:
            typer.echo(f"[{idx}/{total_levels}] waiting {pause_seconds:.2f}s before next concurrency level")
            sys.stdout.flush()
            time.sleep(pause_seconds)

    print_comparison(run_summaries)

    combined = {
        "mode": "multi_concurrency" if len(run_summaries) > 1 else "single_concurrency",
        "target_type": bench_cfg.target.type,
        "target_url": (
            bench_cfg.target.http.url
            if bench_cfg.target.type == "http" and bench_cfg.target.http is not None
            else (bench_cfg.target.llm.url if bench_cfg.target.llm is not None else "")
        ),
        "target_model_name": (
            bench_cfg.target.llm.model_name
            if bench_cfg.target.type == "llm" and bench_cfg.target.llm is not None
            else ""
        ),
        "concurrency_levels": bench_cfg.run.concurrency_levels,
        "results": [{k: v for k, v in item.items() if k != "records"} for item in run_summaries],
        "records": all_records,
    }

    summary_path, csv_path, html_path = write_reports(combined, Path(bench_cfg.run.output_dir))
    typer.echo(f"summary written: {summary_path}")
    typer.echo(f"requests written: {csv_path}")
    typer.echo(f"html written: {html_path}")


@app.command()
def ping(config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True)) -> None:
    """Validate config by sending a single request without running full benchmark."""
    bench_cfg = load_config(config)
    record = asyncio.run(_ping_once(bench_cfg))

    target_kind = bench_cfg.target.type.upper()
    typer.echo(f"ping target={target_kind} ok={record.ok}")
    typer.echo(f"latency_ms={record.latency_ms:.2f}")

    if record.status_code is not None:
        typer.echo(f"status_code={record.status_code}")

    if record.question:
        typer.echo(f"question={record.question}")

    # Always print response content for quick config verification.
    response_text = record.response_text if record.response_text is not None else ""
    typer.echo("--- RESPONSE_TEXT_BEGIN ---")
    typer.echo(response_text if response_text else "<empty>")
    typer.echo("--- RESPONSE_TEXT_END ---")

    if record.error_type or record.error_message:
        typer.echo(f"error_type={record.error_type or 'unknown'}")
        typer.echo(f"error_message={record.error_message or ''}")

    if record.ok:
        typer.echo("ping success")
        return

    raise typer.Exit(code=1)
