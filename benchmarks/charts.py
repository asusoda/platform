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


def short(value, unit):
    if unit == "ms" and value >= 1000:
        return f"{value / 1000:.1f} s"
    digits = {"s": 2, "tokens": 0}.get(unit, 1)
    return f"{value:,.{digits}f} {unit}"


def rounded(ms):
    """A time in ms with no more digits than a reader needs: 30 ms, 815 ms, 2.6 s, 10 s."""
    if ms >= 1000:
        seconds = ms / 1000
        return f"{seconds:.0f} s" if seconds == round(seconds) else f"{seconds:.1f} s"
    return f"{ms:.0f} ms"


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


def frame(theme, title, body, height=HEIGHT):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" '
        f'font-family=\'{FONT}\' role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title>"
        f'<rect width="{WIDTH}" height="{height}" rx="8" fill="{theme["surface"]}"/>' + "".join(body) + "</svg>\n"
    )


def scaling_chart(theme, title, note, users, points, labelled, ticks):
    """p95 response time against people browsing at once, both on log scales, with reference lines at 100 ms and 1 s.

    points: {people: (median, min, max)} in ms. labelled: {people: (text-anchor, dx, dy)} for the values written next to
    their point.
    ticks: the loads named on the x axis.
    """
    width, height = WIDTH, 340
    left, right, top, bottom = 80, 40, 64, 48
    plot_w, plot_h = width - left - right, height - top - bottom
    low = 10 ** math.floor(math.log10(min(lo for _, lo, _ in points.values())))
    high = 10 ** math.ceil(math.log10(max(hi for _, _, hi in points.values())))
    span = math.log10(high / low)
    steps = math.log2(users[-1] / users[0])  # x is log scale: any load sits at its log, not at its index

    def x(count):
        return left + plot_w * math.log2(count / users[0]) / steps

    def y(ms):
        return top + plot_h * (1 - math.log10(ms / low) / span)

    body = [text(24, 28, title, theme, size=15, color="ink", weight=600)]
    body.append(text(24, 46, note, theme, size=12))
    references = {100: "feels instant, 100 ms", 1000: "1 second"}
    value = low
    while value <= high:
        if value not in references:
            body.append(
                f'<line x1="{left}" x2="{left + plot_w}" y1="{y(value):.1f}" y2="{y(value):.1f}" '
                f'stroke="{theme["axis"] if value == low else theme["grid"]}" stroke-width="1"/>'
            )
        body.append(text(left - 8, y(value) + 4, rounded(value), theme, size=11, anchor="end"))
        value *= 10
    for ms, label in references.items():
        if low < ms < high:
            body.append(
                f'<line x1="{left}" x2="{left + plot_w}" y1="{y(ms):.1f}" y2="{y(ms):.1f}" stroke="{theme["muted"]}" '
                f'stroke-width="1" stroke-dasharray="4 4"/>'
            )
            body.append(text(left + plot_w, y(ms) - 6, label, theme, size=11, anchor="end"))
    for count in ticks:
        body.append(text(x(count), top + plot_h + 18, f"{count:,}", theme, size=11, anchor="middle"))
    body.append(text(left + plot_w / 2, top + plot_h + 38, "people browsing at once", theme, anchor="middle"))
    body.append(
        f'<text transform="translate(16 {top + plot_h / 2:.1f}) rotate(-90)" font-size="12" text-anchor="middle" '
        f'fill="{theme["muted"]}">p95 response time</text>'
    )
    color = theme["series"][0]
    path = " ".join(f"{'M' if i == 0 else 'L'}{x(c):.1f},{y(points[c][0]):.1f}" for i, c in enumerate(users))
    body.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
    for count in users:
        median, lo, hi = points[count]
        if hi > lo:
            body.append(
                f'<line x1="{x(count):.1f}" x2="{x(count):.1f}" y1="{y(lo):.1f}" y2="{y(hi):.1f}" stroke="{color}" '
                f'stroke-width="1.5" stroke-linecap="round"/>'
            )
        body.append(
            f'<circle cx="{x(count):.1f}" cy="{y(median):.1f}" r="4.5" fill="{color}" stroke="{theme["surface"]}" '
            f'stroke-width="2"/>'
        )
    for count, (anchor, dx, dy) in labelled.items():  # placed by hand so that no label sits on a line
        median = points[count][0]
        body.append(text(x(count) + dx, y(median) + dy, rounded(median), theme, color="ink", weight=600, anchor=anchor))
    return frame(theme, title, body, height)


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


def scaling():
    path = RESULTS / "load-people" / "results.jsonl"
    p95 = load_rows(path, "p95_ms")
    people = sorted(c for _, _, c in p95)
    points = {c: p95["cache", "mixed_90_10", c] for c in people}
    limit = max(c for c in people if points[c][0] < 1000)  # the most people before the p95 passes a second
    bound = next(ms for ms in (50, 100, 150, 200, 250, 300, 400, 500, 750, 1000) if points[limit][0] < ms)
    return lambda theme: scaling_chart(
        theme,
        f"With {limit:,} people browsing at once, 95% of requests finish in under {rounded(bound)}",
        "Each person sends about one request every 10 s. One server, median of 3 runs.",
        people,
        points,
        {
            people[0]: ("start", 10, -10),
            limit: ("start", 10, 18),
            people[-1]: ("end", 6, 24),
        },
        [c for c in people if math.log2(c / people[0]).is_integer()],
    )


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
    "scaling": scaling,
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
