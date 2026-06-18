from __future__ import annotations

import csv
from datetime import datetime
from html import escape
import json
from pathlib import Path


def _rows_to_html_table(rows: list[dict], columns: list[str]) -> str:
    head = "".join(f"<th>{escape(col)}</th>" for col in columns)
    body_rows: list[str] = []

    def _preview_text(text: str, max_chars: int = 80) -> str:
        if len(text) <= max_chars:
            return text
        return text[:max_chars] + "..."

    for row in rows:
        row_cells: list[str] = []
        for col in columns:
            value = str(row.get(col, ""))
            if col == "question":
                preview = _preview_text(value)
                escaped_full = escape(value)
                escaped_preview = escape(preview)
                if len(value) > 80:
                    row_cells.append(
                        "<td class=\"question-col\">"
                        "<details class=\"question-details\">"
                        f"<summary><span class=\"question-preview\" title=\"{escaped_full}\">{escaped_preview}</span></summary>"
                        f"<div class=\"question-full\">{escaped_full}</div>"
                        "</details>"
                        "</td>"
                    )
                else:
                    row_cells.append(
                        f"<td class=\"question-col\"><div class=\"question-preview question-preview--plain\" title=\"{escaped_full}\">{escaped_full}</div></td>"
                    )
            else:
                row_cells.append(f"<td>{escape(value)}</td>")

        cells = "".join(row_cells)
        body_rows.append(f"<tr>{cells}</tr>")
    return (
        "<table><thead><tr>"
        + head
        + "</tr></thead><tbody>"
        + "".join(body_rows)
        + "</tbody></table>"
    )


def _value_by_path(row: dict, path: str) -> float:
    current = row
    for key in path.split("."):
        if not isinstance(current, dict):
            return 0.0
        current = current.get(key)
    if isinstance(current, (int, float)):
        return float(current)
    return 0.0


def _build_series_chart_svg(rows: list[dict], title: str, series: list[dict[str, str]]) -> str:
    if not rows:
        return "<p>No data.</p>"

    width = 520
    height = 190
    margin_left = 44
    margin_right = 12
    margin_top = 20
    margin_bottom = 30

    points_area_width = width - margin_left - margin_right
    points_area_height = height - margin_top - margin_bottom
    series_values = [
        [_value_by_path(row, item["path"]) for row in rows]
        for item in series
    ]
    all_values = [value for values in series_values for value in values]
    max_value = max(all_values) if all_values else 1.0
    if max_value <= 0:
        max_value = 1.0

    if len(rows) == 1:
        x_positions = [margin_left + points_area_width / 2]
    else:
        x_positions = [margin_left + i * points_area_width / (len(rows) - 1) for i in range(len(rows))]

    x_ticks = []
    for idx, row in enumerate(rows):
        x = x_positions[idx]
        label = str(row.get("concurrency", ""))
        x_ticks.append(
            f"<line x1=\"{x:.2f}\" y1=\"{height - margin_bottom}\" x2=\"{x:.2f}\" y2=\"{height - margin_bottom + 4}\" stroke=\"#6b7280\" />"
        )
        x_ticks.append(
            f"<text x=\"{x:.2f}\" y=\"{height - margin_bottom + 16}\" text-anchor=\"middle\" font-size=\"10\" fill=\"#374151\">{escape(label)}</text>"
        )

    y_ticks = []
    for i in range(5):
        ratio = i / 4
        y = margin_top + points_area_height - ratio * points_area_height
        tick_value = max_value * ratio
        y_ticks.append(f"<line x1=\"{margin_left - 4}\" y1=\"{y:.2f}\" x2=\"{margin_left}\" y2=\"{y:.2f}\" stroke=\"#6b7280\" />")
        y_ticks.append(f"<line x1=\"{margin_left}\" y1=\"{y:.2f}\" x2=\"{width - margin_right}\" y2=\"{y:.2f}\" stroke=\"#f3f4f6\" />")
        y_ticks.append(
            f"<text x=\"{margin_left - 7}\" y=\"{y + 3:.2f}\" text-anchor=\"end\" font-size=\"10\" fill=\"#6b7280\">{tick_value:.2f}</text>"
        )

    paths = []
    dots = []
    legend = []
    for series_idx, meta in enumerate(series):
        color = meta["color"]
        label = meta["label"]
        values = series_values[series_idx]
        y_positions = [margin_top + points_area_height - (v / max_value) * points_area_height for v in values]
        polyline = " ".join(f"{x:.2f},{y:.2f}" for x, y in zip(x_positions, y_positions))
        paths.append(f"<polyline fill=\"none\" stroke=\"{color}\" stroke-width=\"2\" points=\"{polyline}\" />")
        legend.append(
            f"<span class=\"legend-item\"><span class=\"legend-dot\" style=\"background:{color}\"></span>{escape(label)}</span>"
        )
        for idx, value in enumerate(values):
            x = x_positions[idx]
            y = y_positions[idx]
            concurrency = rows[idx].get("concurrency")
            tip_text = escape(f"{label} | concurrency={concurrency} | value={value:.2f}")
            dots.append(
                f"<circle class=\"chart-point\" cx=\"{x:.2f}\" cy=\"{y:.2f}\" r=\"2.5\" fill=\"{color}\" data-tip=\"{tip_text}\"></circle>"
            )

    return (
        f"<div class=\"chart\"><h3>{escape(title)}</h3><div class=\"legend\">{''.join(legend)}</div><div class=\"chart-tooltip\" aria-hidden=\"true\"></div>"
        f"<svg viewBox=\"0 0 {width} {height}\" role=\"img\" aria-label=\"{escape(title)}\">"
        f"<line x1=\"{margin_left}\" y1=\"{height - margin_bottom}\" x2=\"{width - margin_right}\" y2=\"{height - margin_bottom}\" stroke=\"#9ca3af\" />"
        f"<line x1=\"{margin_left}\" y1=\"{margin_top}\" x2=\"{margin_left}\" y2=\"{height - margin_bottom}\" stroke=\"#9ca3af\" />"
        + "".join(y_ticks)
        + "".join(x_ticks)
        + "".join(paths)
        + "".join(dots)
        + "</svg></div>"
    )


def _build_html_report(summary_payload: dict, records: list[dict]) -> str:
    summary_rows = summary_payload.get("results", [])
    target_type = str(summary_payload.get("target_type", "")).lower()
    target_url = str(summary_payload.get("target_url", ""))
    target_model_name = str(summary_payload.get("target_model_name", ""))
    is_llm = target_type == "llm" or any(
        isinstance(row, dict) and row.get("target_type") == "llm" for row in records
    )
    summary_table_rows: list[dict] = []
    for row in summary_rows:
        latency = row.get("latency_ms", {}) if isinstance(row.get("latency_ms"), dict) else {}
        ttft = row.get("ttft_ms", {}) if isinstance(row.get("ttft_ms"), dict) else {}
        tps = row.get("tps", {}) if isinstance(row.get("tps"), dict) else {}
        summary_row = {
            "concurrency": row.get("concurrency", ""),
            "total_requests": row.get("total_requests", ""),
            "success_requests": row.get("success_requests", ""),
            "failed_requests": row.get("failed_requests", ""),
            "success_rate": f"{float(row.get('success_rate', 0.0)) * 100:.2f}%",
            "elapsed_seconds": f"{float(row.get('elapsed_seconds', 0.0)):.3f}",
            "rps": f"{float(row.get('rps', 0.0)):.2f}",
            "latency_p50_ms": f"{float(latency.get('p50', 0.0)):.2f}",
            "latency_p90_ms": f"{float(latency.get('p90', 0.0)):.2f}",
            "latency_p95_ms": f"{float(latency.get('p95', 0.0)):.2f}",
            "latency_p99_ms": f"{float(latency.get('p99', 0.0)):.2f}",
            "latency_avg_ms": f"{float(latency.get('avg', 0.0)):.2f}",
        }
        if is_llm:
            summary_row.update(
                {
                    "ttft_p50_ms": f"{float(ttft.get('p50', 0.0)):.2f}",
                    "ttft_p90_ms": f"{float(ttft.get('p90', 0.0)):.2f}",
                    "ttft_p95_ms": f"{float(ttft.get('p95', 0.0)):.2f}",
                    "ttft_p99_ms": f"{float(ttft.get('p99', 0.0)):.2f}",
                    "ttft_samples": str(ttft.get("samples", 0)),
                    "tps_avg": f"{float(tps.get('avg', 0.0)):.2f}",
                    "tps_samples": str(tps.get("samples", 0)),
                }
            )
        summary_table_rows.append(summary_row)

    summary_columns = [
        "concurrency",
        "total_requests",
        "success_requests",
        "failed_requests",
        "success_rate",
        "elapsed_seconds",
        "rps",
        "latency_p50_ms",
        "latency_p90_ms",
        "latency_p95_ms",
        "latency_p99_ms",
        "latency_avg_ms",
    ]
    if is_llm:
        summary_columns.extend(
            [
                "ttft_p50_ms",
                "ttft_p90_ms",
                "ttft_p95_ms",
                "ttft_p99_ms",
                "ttft_samples",
                "tps_avg",
                "tps_samples",
            ]
        )

    detail_columns = [col for col in records[0].keys() if col != "concurrency"] if records else []
    if not is_llm:
        detail_columns = [
            col for col in detail_columns if col not in {"ttft_ms", "tps", "tps_is_fallback", "question"}
        ]
    grouped_records: dict[str, list[dict]] = {}
    for row in records:
        key = str(row.get("concurrency", "unknown"))
        grouped_records.setdefault(key, []).append(row)

    tab_labels = sorted(grouped_records.keys(), key=lambda item: int(item) if item.isdigit() else item)
    tabs_html_parts: list[str] = []
    panels_html_parts: list[str] = []
    for idx, label in enumerate(tab_labels):
        selected = "true" if idx == 0 else "false"
        active_class = " active" if idx == 0 else ""
        tab_id = f"tab-{label}"
        panel_id = f"panel-{label}"
        tabs_html_parts.append(
            f"<button class=\"tab-btn{active_class}\" role=\"tab\" aria-selected=\"{selected}\" aria-controls=\"{panel_id}\" id=\"{tab_id}\" data-target=\"{panel_id}\">Concurrency {escape(label)}</button>"
        )
        panels_html_parts.append(
            f"<div id=\"{panel_id}\" class=\"tab-panel{active_class}\" role=\"tabpanel\" aria-labelledby=\"{tab_id}\">"
            f"<div class=\"scroll\">{_rows_to_html_table(grouped_records[label], detail_columns)}</div>"
            "</div>"
        )

    details_html = (
        "<p>No request records.</p>"
        if not records
        else "<div class=\"tabs\" role=\"tablist\">"
        + "".join(tabs_html_parts)
        + "</div><div class=\"tab-panels\">"
        + "".join(panels_html_parts)
        + "</div>"
    )
    charts_html = "".join(
        [
            _build_series_chart_svg(
                summary_rows,
                "Concurrency vs RPS",
                [{"path": "rps", "label": "RPS", "color": "#2563eb"}],
            ),
            _build_series_chart_svg(
                summary_rows,
                "Concurrency vs Latency Percentiles (ms)",
                [
                    {"path": "latency_ms.p90", "label": "P90", "color": "#16a34a"},
                    {"path": "latency_ms.p95", "label": "P95", "color": "#dc2626"},
                    {"path": "latency_ms.p99", "label": "P99", "color": "#d97706"},
                ],
            ),
            _build_series_chart_svg(
                summary_rows,
                "Concurrency vs Success Requests",
                [{"path": "success_requests", "label": "Success Requests", "color": "#7c3aed"}],
            ),
        ]
    )
    summary_metric_note_html = (
        "<div class=\"muted\">RPS = requests per second (overall throughput); "
        "TPS = tokens per second (model generation speed).</div>"
        if is_llm
        else "<div class=\"muted\">RPS = requests per second (overall throughput).</div>"
    )
    report_meta = (
        f"mode={escape(str(summary_payload.get('mode', 'single_concurrency')))}; "
        f"levels={escape(str(summary_payload.get('concurrency_levels', [])))}; "
        f"target={escape(target_url)}"
    )
    if is_llm and target_model_name:
        report_meta += f"; model={escape(target_model_name)}"

    return f"""<!doctype html>
<html lang=\"en\">
<head>
    <meta charset=\"utf-8\" />
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
    <title>BenchTester Report</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin: 24px; color: #111827; }}
        h1, h2 {{ margin: 0 0 12px 0; }}
        .section {{ margin-bottom: 28px; }}
        table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
        th, td {{ border: 1px solid #e5e7eb; padding: 8px; text-align: left; vertical-align: top; }}
        th {{ background: #f3f4f6; position: sticky; top: 0; }}
        .muted {{ color: #6b7280; margin-bottom: 8px; }}
        .scroll {{ overflow: auto; max-height: 65vh; border: 1px solid #e5e7eb; }}
        .charts {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }}
        .chart {{ border: 1px solid #e5e7eb; border-radius: 10px; padding: 8px; background: #ffffff; }}
        .chart h3 {{ margin: 0 0 6px 0; font-size: 12px; color: #111827; }}
        .chart {{ position: relative; }}
        .chart-tooltip {{
            position: absolute;
            display: none;
            pointer-events: none;
            z-index: 10;
            background: rgba(17, 24, 39, 0.96);
            color: #fff;
            border-radius: 6px;
            padding: 6px 8px;
            font-size: 11px;
            line-height: 1.3;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
            white-space: nowrap;
            transform: translate(-50%, calc(-100% - 10px));
        }}
        .legend {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; }}
        .legend-item {{ display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: #374151; }}
        .legend-dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
        .tabs {{ display: flex; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }}
        .tab-btn {{ border: 1px solid #d1d5db; background: #fff; color: #111827; padding: 6px 12px; border-radius: 8px; cursor: pointer; font-size: 13px; }}
        .tab-btn.active {{ background: #111827; color: #fff; border-color: #111827; }}
        .tab-panel {{ display: none; }}
        .tab-panel.active {{ display: block; }}
        .question-col {{ min-width: 320px; max-width: 480px; }}
        .question-details > summary {{ cursor: pointer; list-style: none; }}
        .question-details > summary::-webkit-details-marker {{ display: none; }}
        .question-preview {{ display: block; max-width: 440px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #1f2937; }}
        .question-preview--plain {{ cursor: default; }}
        .question-full {{ margin-top: 6px; padding: 8px; border-radius: 6px; background: #f9fafb; border: 1px solid #e5e7eb; white-space: pre-wrap; word-break: break-word; max-width: 440px; }}
        svg {{ width: 100%; height: auto; display: block; }}
        @media (max-width: 1400px) {{ .charts {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
        @media (max-width: 900px) {{ .charts {{ grid-template-columns: 1fr; }} }}
    </style>
</head>
<body>
    <div class=\"section\">
        <h1>BenchTester Report</h1>
        <div class="muted">{report_meta}</div>
        <div class=\"charts\">{charts_html}</div>
        <h2>Summary</h2>
            {summary_metric_note_html}
                {_rows_to_html_table(summary_table_rows, summary_columns) if summary_table_rows else '<p>No summary rows.</p>'}
    </div>
    <div class=\"section\">
        <h2>Request Details</h2>
                {details_html}
    </div>
        <script>
            (function () {{
                const buttons = Array.from(document.querySelectorAll('.tab-btn'));
                const panels = Array.from(document.querySelectorAll('.tab-panel'));
                buttons.forEach((btn) => {{
                    btn.addEventListener('click', () => {{
                        const target = btn.getAttribute('data-target');
                        buttons.forEach((item) => {{
                            item.classList.remove('active');
                            item.setAttribute('aria-selected', 'false');
                        }});
                        panels.forEach((panel) => panel.classList.remove('active'));
                        btn.classList.add('active');
                        btn.setAttribute('aria-selected', 'true');
                        const activePanel = document.getElementById(target);
                        if (activePanel) activePanel.classList.add('active');
                    }});
                }});

                const charts = Array.from(document.querySelectorAll('.chart'));
                charts.forEach((chart) => {{
                    const tooltip = chart.querySelector('.chart-tooltip');
                    if (!tooltip) return;
                    const points = Array.from(chart.querySelectorAll('.chart-point'));

                    const hideTip = () => {{
                        tooltip.style.display = 'none';
                        tooltip.setAttribute('aria-hidden', 'true');
                    }};

                    points.forEach((point) => {{
                        point.addEventListener('mouseenter', (ev) => {{
                            const text = point.getAttribute('data-tip') || '';
                            tooltip.textContent = text;
                            tooltip.style.display = 'block';
                            tooltip.setAttribute('aria-hidden', 'false');
                            const rect = chart.getBoundingClientRect();
                            const x = ev.clientX - rect.left;
                            const y = ev.clientY - rect.top;
                            tooltip.style.left = `${{x}}px`;
                            tooltip.style.top = `${{y}}px`;
                        }});

                        point.addEventListener('mousemove', (ev) => {{
                            const rect = chart.getBoundingClientRect();
                            const x = ev.clientX - rect.left;
                            const y = ev.clientY - rect.top;
                            tooltip.style.left = `${{x}}px`;
                            tooltip.style.top = `${{y}}px`;
                        }});

                        point.addEventListener('mouseleave', hideTip);
                    }});

                    chart.addEventListener('mouseleave', hideTip);
                }});
            }})();
        </script>
</body>
</html>
"""


def write_reports(summary: dict, output_dir: Path) -> tuple[Path, Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    run_stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    run_dir = output_dir / f"run_{run_stamp}"
    # Handle rare timestamp collisions by appending a numeric suffix.
    suffix = 1
    while run_dir.exists():
        run_dir = output_dir / f"run_{run_stamp}_{suffix}"
        suffix += 1
    run_dir.mkdir(parents=True, exist_ok=False)

    summary_path = run_dir / "summary.json"
    csv_path = run_dir / "requests.csv"
    html_path = run_dir / "report.html"

    summary_path.write_text(json.dumps({k: v for k, v in summary.items() if k != "records"}, ensure_ascii=False, indent=2), encoding="utf-8")

    records = summary.get("records", [])
    if records:
        fieldnames: list[str] = []
        for row in records:
            for key in row.keys():
                if key not in fieldnames:
                    fieldnames.append(key)
        with csv_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records)
    else:
        csv_path.write_text("", encoding="utf-8")

    html_path.write_text(_build_html_report(summary, records), encoding="utf-8")

    return summary_path, csv_path, html_path
