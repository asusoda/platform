"""Draws the benchmark charts as SVG from the raw results in benchmarks/results/.

    python3 benchmarks/charts.py

Writes a light and a dark file of each chart to site/public/benchmarks/. The README, docs/performance.md and the
site's home page show them. Each value is the median of the repeats, and each whisker goes from the min to the max.
Uses only the standard library.
"""

import json
import math
import statistics
from collections import defaultdict
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "benchmarks" / "results"
OUT = ROOT / "site" / "public" / "benchmarks"

# Slots 1 and 2 of a categorical palette checked for color vision deficiency, light and dark steps
THEMES = {
    "light": {
        "surface": "#ffffff",
        "ink": "#191919",
        "muted": "#666666",
        "grid": "#e7e7e7",
        "axis": "#c2c2c2",
        "series": ["#257de0", "#f47230"],
    },
    "dark": {
        "surface": "#191919",
        "ink": "#efefef",
        "muted": "#9c9c9c",
        "grid": "#303030",
        "axis": "#474747",
        "series": ["#338ced", "#e76624"],
    },
}
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'
WIDTH, HEIGHT = 640, 300
LEFT, RIGHT, TOP, BOTTOM = 64, 150, 24, 48


def spread(values):
    return statistics.median(values), min(values), max(values)


def load_rows(path, metric="rps_ok"):
    """Median, min and max of a metric by (variant, scenario, clients) from a results.jsonl."""
    runs = defaultdict(list)
    for line in path.read_text().splitlines():
        row = json.loads(line)
        variant, scenario, _ = row["label"].split("/")
        runs[variant, scenario, row["concurrency"]].append(row[metric])
    return {key: spread(values) for key, values in runs.items()}


def peak(rows, variant, scenario, clients):
    """The (median, min, max) of the client count with the highest median req/s."""
    return max((rows[variant, scenario, c] for c in clients), key=lambda point: point[0])


def short(value, unit):
    if unit == "ms" and value >= 1000:
        return f"{value / 1000:.1f} s"
    digits = {"s": 2, "tokens": 0}.get(unit, 1)
    return f"{value:,.{digits}f} {unit}"


def nice_max(value):
    for power in range(0, 7):
        for step in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8):
            top = step * 10**power
            if top >= value:
                return top
    return value


def text(x, y, body, theme, size=12, anchor="start", color="muted", weight=400):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
        f'fill="{theme[color]}">{escape(body)}</text>'
    )


def frame(theme, title, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" '
        f'font-family=\'{FONT}\' role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title>"
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="8" fill="{theme["surface"]}"/>' + "".join(body) + "</svg>\n"
    )


def line_chart(theme, title, y_label, unit, x_values, series):
    """series: [(name, {x: (median, min, max)})] on a log scale. x is placed evenly by its order (users 1, 8, 32...)."""
    plot_w, plot_h = WIDTH - LEFT - RIGHT, HEIGHT - TOP - BOTTOM
    highest = max(hi for _, points in series for _, _, hi in points.values())
    decades = max(1, math.ceil(math.log10(highest)))
    xs = {x: LEFT + plot_w * i / (len(x_values) - 1) for i, x in enumerate(x_values)}

    def y(value):
        return TOP + plot_h * (1 - math.log10(max(value, 1)) / decades)

    body = []
    for power in range(decades + 1):
        value = 10**power
        body.append(
            f'<line x1="{LEFT}" x2="{LEFT + plot_w}" y1="{y(value):.1f}" y2="{y(value):.1f}" '
            f'stroke="{theme["axis"] if power == 0 else theme["grid"]}" stroke-width="1"/>'
        )
        body.append(text(LEFT - 8, y(value) + 4, f"{value:,}", theme, anchor="end"))
    for x, px in xs.items():
        body.append(text(px, TOP + plot_h + 18, str(x), theme, anchor="middle"))
    body.append(text(LEFT + plot_w / 2, HEIGHT - 8, "concurrent users", theme, anchor="middle"))
    body.append(
        f'<text transform="translate(16 {TOP + plot_h / 2:.1f}) rotate(-90)" font-size="12" text-anchor="middle" '
        f'fill="{theme["muted"]}">{escape(y_label)}</text>'
    )
    for index, (name, points) in enumerate(series):
        color = theme["series"][index]
        path = " ".join(f"{'M' if i == 0 else 'L'}{xs[x]:.1f},{y(points[x][0]):.1f}" for i, x in enumerate(x_values))
        body.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
        for x in x_values:
            median, low, high = points[x]
            body.append(
                f'<line x1="{xs[x]:.1f}" x2="{xs[x]:.1f}" y1="{y(low):.1f}" y2="{y(high):.1f}" '
                f'stroke="{color}" stroke-width="1.5" stroke-linecap="round"/>'
            )
            body.append(
                f'<circle cx="{xs[x]:.1f}" cy="{y(median):.1f}" r="4.5" fill="{color}" '
                f'stroke="{theme["surface"]}" stroke-width="2"/>'
            )
        first, last = points[x_values[0]][0], points[x_values[-1]][0]
        body.append(text(xs[x_values[0]] + 10, y(first) - 10, short(first, unit), theme, color="ink", weight=600))
        body.append(text(xs[x_values[-1]] + 14, y(last) - 2, name, theme, size=13, color="ink", weight=600))
        body.append(text(xs[x_values[-1]] + 14, y(last) + 14, short(last, unit), theme))
    return frame(theme, title, body)


def bar_chart(theme, title, unit, bars, label_width=170):
    """Horizontal bars. bars: [(label, sublabel, (median, min, max), series index, note)]. An empty label groups a bar
    with the one above it."""
    left, right = label_width, 150
    plot_w = WIDTH - left - right
    row_h = (HEIGHT - TOP - 16) / len(bars)
    top = nice_max(max(high for _, _, (_, _, high), _, _ in bars))
    body = [
        f'<line x1="{left}" x2="{left}" y1="{TOP - 4}" y2="{HEIGHT - 16}" stroke="{theme["axis"]}" stroke-width="1"/>'
    ]
    for i, (label, sublabel, (median, low, high), index, note) in enumerate(bars):
        color = theme["series"][index]
        middle = TOP + row_h * (i + 0.5)
        width = max(plot_w * median / top, 6)
        bar_h = min(34, row_h * 0.62)
        if label:
            body.append(text(left - 12, middle - 2, label, theme, size=13, anchor="end", color="ink", weight=600))
            body.append(text(left - 12, middle + 14, sublabel, theme, size=11, anchor="end"))
        else:
            body.append(text(left - 12, middle + 4, sublabel, theme, size=11, anchor="end"))
        body.append(
            f'<path d="M{left},{middle - bar_h / 2:.1f} h{width - 4:.1f} a4,4 0 0 1 4,4 v{bar_h - 8:.1f} '
            f'a4,4 0 0 1 -4,4 h{-(width - 4):.1f} z" fill="{color}"/>'
        )
        end = left + plot_w * high / top
        if high > low:
            body.append(
                f'<line x1="{left + plot_w * low / top:.1f}" x2="{end:.1f}" y1="{middle:.1f}" y2="{middle:.1f}" '
                f'stroke="{theme["ink"]}" stroke-width="1.5" stroke-linecap="round" opacity="0.6"/>'
            )
        value = short(median, unit) + (f" · {note}" if note else "")
        body.append(text(max(end, left + width) + 8, middle + 4, value, theme, color="ink", weight=600))
    return frame(theme, title, body)


def wait_time():
    rows = load_rows(RESULTS / "load-main" / "results.jsonl", "p95_ms")
    users = [1, 8, 32, 128]
    series = [
        ("cache on", {c: rows["cache", "officer_users", c] for c in users}),
        ("cache off", {c: rows["nocache", "officer_users", c] for c in users}),
    ]
    return lambda theme: line_chart(
        theme,
        "p95 time an officer waits for the member list, response cache on and off",
        "p95 response time, ms (log scale)",
        "ms",
        users,
        series,
    )


def capacity():
    main = load_rows(RESULTS / "load-main" / "results.jsonl")
    fix = load_rows(RESULTS / "cache-fix" / "results.jsonl")
    pairs = [
        ("Member list", "cache off", peak(main, "nocache", "officer_users", [1, 8, 32, 128])),
        ("", "cache on", peak(main, "cache", "officer_users", [1, 8, 32, 128])),
        ("Reads + writes", "writes clear all orgs", peak(fix, "before", "mixed_90_10", [1, 8, 32])),
        ("", "writes clear one org", peak(fix, "after", "mixed_90_10", [1, 8, 32])),
    ]
    bars = []
    for i, (label, sublabel, point) in enumerate(pairs):
        note = f"{point[0] / pairs[i - 1][2][0]:.1f}x" if i % 2 else ""
        bars.append((label, sublabel, point, 0 if i % 2 else 1, note))
    return lambda theme: bar_chart(theme, "Peak requests per second on one server, before and after", "req/s", bars)


def migration():
    bars = []
    for name in ("prodlike", "x10", "x100"):
        folder = RESULTS / f"migration-{name}"
        walls = [float((folder / f"time-{i}.txt").read_text().split()[1]) for i in (1, 2, 3)]
        checks = [json.loads((folder / f"checksum-{i}.json").read_text()) for i in (0, 1, 2, 3)]
        rows = checks[0]["rows_compared"]
        lost = "0 lost" if all(check["all_match"] for check in checks) else "MISMATCH"
        bars.append((f"{rows:,} rows", name, spread(walls), 0, lost))
    return lambda theme: bar_chart(theme, "Time to move the database from SQLite to Postgres, by size", "s", bars)


def agent_cost():
    listing = json.loads((RESULTS / "surface-main" / "tool_listing.json").read_text())
    layered, flat = listing["listed_tokens_est"], listing["flat_tokens_est"]
    bars = [
        ("Layered", f"{listing['listed_tools']} tools", (layered, layered, layered), 0, "est."),
        ("Flat", f"{listing['flat_tools']} tools", (flat, flat, flat), 1, "est."),
    ]
    return lambda theme: bar_chart(
        theme, "Tokens an agent reads to list its tools, estimated as bytes / 4", "tokens", bars, label_width=120
    )


CHARTS = {
    "wait-time": wait_time,
    "capacity": capacity,
    "migration": migration,
    "agent-cost": agent_cost,
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in CHARTS.items():
        draw = build()
        for mode, theme in THEMES.items():
            (OUT / f"{name}-{mode}.svg").write_text(draw(theme))
            print(OUT.relative_to(ROOT) / f"{name}-{mode}.svg")


if __name__ == "__main__":
    main()
