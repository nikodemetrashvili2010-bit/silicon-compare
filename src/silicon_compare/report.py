import csv
import html
import io
import json
import os
import shutil
import tempfile
from pathlib import Path


def escape(value):
    return html.escape(str(value), quote=True)


def display(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def table(headers, rows):
    head = "".join(f"<th scope='col'>{escape(header)}</th>" for header in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(display(cell))}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def scatter(points):
    # Both axes share a scale, so the diagonal really represents y = x.
    values = [value for point in points for value in (point["predicted"], point["mean"])]
    low, high = min(values), max(values)
    pad = (high - low) * 0.08 or max(abs(low) * 0.08, 1)
    low, high = low - pad, high + pad
    def x(value):
        return 105 + 425 * (value - low) / (high - low)
    def y(value):
        return 350 - 300 * (value - low) / (high - low)
    parts = ["<svg viewBox='0 0 570 420' role='img' aria-label='Predicted versus measured mean, with equality line'>",
             "<rect x='105' y='50' width='425' height='300' fill='#f5f8fa' stroke='#ccd6de'/>",
             "<line x1='105' y1='350' x2='530' y2='50' stroke='#788791' stroke-dasharray='5 4'/>"]
    for index in range(5):
        value = low + index * (high - low) / 4
        parts.append(f"<text x='{x(value):.2f}' y='374' text-anchor='middle'>{value:.4g}</text>")
        parts.append(f"<text x='95' y='{y(value) + 4:.2f}' text-anchor='end'>{value:.4g}</text>")
    for point in points:
        label = escape(f"{point['device']}, {point['item']}: predicted {point['predicted']:.6g}, mean {point['mean']:.6g}")
        parts.append(f"<circle cx='{x(point['predicted']):.2f}' cy='{y(point['mean']):.2f}' r='4' fill='#096a72'><title>{label}</title></circle>")
    parts.append(f"<text x='300' y='406' text-anchor='middle'>Predicted ({escape(points[0]['unit'])})</text>")
    parts.append(f"<text x='16' y='200' text-anchor='middle' transform='rotate(-90 16 200)'>Measured mean ({escape(points[0]['unit'])})</text></svg>")
    return "".join(parts)


STYLE = """
body {font: 16px/1.55 system-ui, sans-serif; color:#182e3b; margin:0; background:#f3f6f8}
main {max-width:1100px; margin:0 auto; padding:36px 24px 64px}
h1 {font-size:34px; margin:0 0 12px} h2 {font-size:22px; margin-top:32px}
h3 {font-size:17px} p {max-width:82ch} code {overflow-wrap:anywhere}
section {background:white; border:1px solid #d7e0e6; border-radius:8px; padding:20px; margin:20px 0}
.notice {padding:14px 18px; border-left:5px solid #b06900; background:#fff2d6}
.scroll {overflow:auto} table {border-collapse:collapse; width:100%; font-size:14px}
th,td {padding:9px 12px; text-align:left; border-bottom:1px solid #e3e9ed; white-space:nowrap}
th {background:#edf3f5} svg {width:min(100%,570px); display:block; font:12px system-ui,sans-serif}
summary {cursor:pointer; font-weight:600} .muted {color:#536873} a {color:#096a72}
@media print {body {background:white} main {padding:0} section {break-inside:avoid} .scroll {overflow:visible} th,td {white-space:normal}}
"""


def render_html(result):
    metadata = result["metadata"]
    title = f"{metadata.get('design') or 'Circuit'} comparison"
    parts = ["<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
             f"<title>{escape(title)}</title><style>{STYLE}</style><main>", f"<h1>{escape(title)}</h1>"]
    source = metadata["source"]
    if source == "synthetic":
        parts.append("<p class='notice'><strong>Synthetic example.</strong> These readings were generated to exercise the software. They provide no evidence of chip performance.</p>")
    elif source == "unspecified":
        parts.append("<p class='notice'>Measurement origin was not declared.</p>")
    else:
        parts.append(f"<p class='muted'>Measurement source declared by the input metadata: {escape(source)}.</p>")
    checks = result["checks"]
    parts.append(f"<p>{len(result['devices'])} device(s). {checks['missing_points']} missing point(s). {checks['excluded_readings']} excluded reading(s).</p>")
    if checks["max_error_percent"] is not None:
        parts.append(f"<p>Mean relative error limit: {checks['max_error_percent']:g}%. {len(checks['threshold_failures'])} point(s) exceed the limit or have an undefined percentage.</p>")
    parts.append("<p>Each device is compared separately. Groups with missing items have no aggregate statistics. Frequency spread is (max - min) / mean, using each item's mean across valid repeats.</p>")
    for group in result["groups"]:
        fields = ("device", "metric", "condition", "group")
        label = " / ".join(group[field] for field in fields)
        points = [point for point in result["points"] if all(point[field] == group[field] for field in fields)]
        parts.append(f"<section><h2>{escape(label)}</h2><p>Coverage: {group['matched']} / {group['expected']} items. Unit: {escape(group['unit'])}.</p>")
        summary = group["summary"]
        if summary:
            labels = {"mean_absolute_error": "Mean absolute error", "mean_absolute_error_percent": "Mean absolute percentage error (%)", "relative_error_points": "Items with defined percentage error", "pearson_r": "Pearson r", "spearman_r": "Spearman r", "predicted_spread_percent": "Predicted frequency spread (%)", "measured_spread_percent": "Measured frequency spread (%)", "spread_error_percentage_points": "Spread error (percentage points)"}
            parts.append(table(["Statistic", "Value"], [(labels[key], value) for key, value in summary.items()]))
            if summary["spearman_r"] is None:
                parts.append("<p class='muted'>Correlation is undefined for a constant vector or fewer than two items.</p>")
        valid = [point for point in points if point["n"]]
        if valid:
            parts.append(scatter(valid))
        parts.append(table(["Item", "Repeats", "Excluded", "Predicted", "Mean", "Sample SD", "Error", "Error (%)", "Resolution"],
                           [(p["item"], p["n"], p["excluded"], p["predicted"], p["mean"], p["sd"], p["error"], p["error_percent"], p["resolution"]) for p in points]))
        parts.append("</section>")
    parts.append("<h2>Data checks</h2>")
    parts.append(table(["Code", "Finding"], [(w["code"], w["message"]) for w in result["warnings"]]) if result["warnings"] else "<p>No data warnings.</p>")
    parts.append("<h2>Provenance</h2>")
    parts.append(table(["Field", "Value"], metadata.items()))
    for kind, info in result["files"].items():
        if info:
            parts.append(f"<p><strong>{escape(kind)}</strong> {escape(info['name'])}<br><code>SHA256 {escape(info['sha256'])}</code></p>")
    parts.append(f"<p class='muted'>silicon-compare {escape(result['tool_version'])}. Input hashes identify files; they do not certify the experiment. Sample SD is undefined for a single reading. Resolution describes one reading and is not a confidence interval. A declared revision match does not prove physical layout equivalence.</p></main></html>")
    return "".join(parts)


def csv_text(rows):
    stream = io.StringIO(newline="")
    fields = list(rows[0]) if rows else []
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    # Neutralize spreadsheet formulas in text copied from input CSVs.
    for row in rows:
        safe = {key: "'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value for key, value in row.items()}
        writer.writerow(safe)
    return stream.getvalue()


def write_report(result, output):
    target = Path(output).resolve()
    if target.exists():
        raise ValueError(f"output already exists: {target}. Choose a new directory.")
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".silicon-compare-", dir=target.parent))
    try:
        (staging / "comparison.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        (staging / "report.html").write_text(render_html(result), encoding="utf-8")
        (staging / "points.csv").write_text(csv_text(result["points"]), encoding="utf-8", newline="")
        rows = [{**{key: value for key, value in group.items() if key != "summary"}, **(group["summary"] or {})} for group in result["groups"]]
        # Missing groups retain the same columns as complete groups.
        columns = dict.fromkeys(key for row in rows for key in row)
        rows = [{key: row.get(key) for key in columns} for row in rows]
        (staging / "summary.csv").write_text(csv_text(rows), encoding="utf-8", newline="")
        os.rename(staging, target)
    except BaseException:
        shutil.rmtree(staging)
        raise
    return target
