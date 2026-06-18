from __future__ import annotations

from rich.console import Console
from rich.table import Table


def print_summary(summary: dict) -> None:
    console = Console()

    overview = Table(title="BenchTester Summary")
    overview.add_column("Metric")
    overview.add_column("Value", justify="right")
    overview.add_row("Total Requests", str(summary["total_requests"]))
    overview.add_row("Success Requests", str(summary["success_requests"]))
    overview.add_row("Failed Requests", str(summary["failed_requests"]))
    overview.add_row("Success Rate", f"{summary['success_rate'] * 100:.2f}%")
    overview.add_row("Elapsed (s)", f"{summary['elapsed_seconds']:.3f}")
    overview.add_row("RPS", f"{summary['rps']:.2f}")
    console.print(overview)

    latency = summary["latency_ms"]
    latency_table = Table(title="Latency (ms)")
    latency_table.add_column("P50", justify="right")
    latency_table.add_column("P90", justify="right")
    latency_table.add_column("P95", justify="right")
    latency_table.add_column("P99", justify="right")
    latency_table.add_column("Avg", justify="right")
    latency_table.add_row(
        f"{latency['p50']:.2f}",
        f"{latency['p90']:.2f}",
        f"{latency['p95']:.2f}",
        f"{latency['p99']:.2f}",
        f"{latency['avg']:.2f}",
    )
    console.print(latency_table)

    records = summary.get("records", [])
    is_llm = any(isinstance(row, dict) and row.get("target_type") == "llm" for row in records)
    if is_llm:
        ttft = summary["ttft_ms"]
        tps = summary["tps"]
        llm_table = Table(title="LLM Metrics")
        llm_table.add_column("TTFT P50 (ms)", justify="right")
        llm_table.add_column("TTFT P90 (ms)", justify="right")
        llm_table.add_column("TTFT P95 (ms)", justify="right")
        llm_table.add_column("TTFT Samples", justify="right")
        llm_table.add_column("TPS Avg", justify="right")
        llm_table.add_column("TPS Samples", justify="right")
        llm_table.add_row(
            f"{ttft['p50']:.2f}",
            f"{ttft['p90']:.2f}",
            f"{ttft['p95']:.2f}",
            str(ttft["samples"]),
            f"{tps['avg']:.2f}",
            str(tps["samples"]),
        )
        console.print(llm_table)

    errors = summary.get("error_distribution", {})
    if errors:
        error_table = Table(title="Error Distribution")
        error_table.add_column("Error Type")
        error_table.add_column("Count", justify="right")
        for k, v in sorted(errors.items(), key=lambda item: item[1], reverse=True):
            error_table.add_row(k, str(v))
        console.print(error_table)

    console.file.flush()


def print_comparison(summaries: list[dict]) -> None:
    if len(summaries) <= 1:
        return

    console = Console()
    table = Table(title="Concurrency Comparison")
    table.add_column("Concurrency", justify="right")
    table.add_column("Success Rate", justify="right")
    table.add_column("RPS", justify="right")
    table.add_column("Latency P50", justify="right")
    table.add_column("Latency P90", justify="right")
    table.add_column("Latency P95", justify="right")

    for summary in summaries:
        latency = summary["latency_ms"]
        table.add_row(
            str(summary["concurrency"]),
            f"{summary['success_rate'] * 100:.2f}%",
            f"{summary['rps']:.2f}",
            f"{latency['p50']:.2f}",
            f"{latency['p90']:.2f}",
            f"{latency['p95']:.2f}",
        )

    console.print(table)
    console.file.flush()
