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


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in CHARTS.items():
        draw = build()
        for mode, theme in THEMES.items():
            (OUT / f"{name}-{mode}.svg").write_text(draw(theme))
            print(OUT.relative_to(ROOT) / f"{name}-{mode}.svg")


# --- Chart kit --------------------------------------------------------------------------------------------------------
#
# The house style: a left-aligned title and one setup line; hairline gridlines on the value axis only; no axis lines
# but the baseline; muted tick labels with tabular figures; one accent for the series the chart is about and grey for
# the rest; at most 3 values written on the chart. The axis and the alt text carry the rest.


def esc(value):
    return escape(str(value), quote=True)


class Canvas:
    """One SVG: a card in the theme's surface, the title and setup line, and a plot box for the chart to draw into."""

    def __init__(self, theme, title, setup, width, plot_height, *, left, right=28, head=72, foot=40):
        self.theme = theme
        self.title = title
        self.width = width
        px, py = theme["pad"]
        self.left = px + left
        self.right = width - px - right
        self.top = py + head
        self.bottom = self.top + plot_height
        self.height = round(self.bottom + foot + py)
        self.parts, self.defs = [], []
        self.text(
            px,
            py + 17,
            title,
            size=theme["title_size"],
            color="ink",
            weight=theme["title_weight"],
            font=theme["title_font"],
        )
        self.text(px, py + 39, setup, size=12.5)

    def add(self, element):
        self.parts.append(element)

    def text(self, x, y, body, *, size=12, color="muted", weight=400, anchor="start", font=None, nums=False):
        family = f' font-family="{esc(font)}"' if font else ""
        style = ' style="font-variant-numeric:tabular-nums"' if nums else ""
        self.add(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
            f'fill="{self.theme[color]}"{family}{style}>{esc(body)}</text>'
        )

    def line(self, x1, y1, x2, y2, color, *, width=1, dash=None, opacity=None, cap="butt"):
        extra = (f' stroke-dasharray="{dash}"' if dash else "") + (f' opacity="{opacity}"' if opacity else "")
        self.add(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}" '
            f'stroke-linecap="{cap}"{extra}/>'
        )

    def path(self, d, color, *, width=2, dash=None, opacity=None):
        extra = (f' stroke-dasharray="{dash}"' if dash else "") + (f' opacity="{opacity}"' if opacity else "")
        self.add(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round" '
            f'stroke-linecap="round"{extra}/>'
        )

    def dot(self, x, y, color, r=4.5, hollow=False):
        """A marker with a 2 px ring of the surface color, so it stays clear where it crosses a line."""
        if hollow:
            self.add(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{self.theme["surface"]}" stroke="{color}" '
                f'stroke-width="2"/>'
            )
        else:
            self.add(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" stroke="{self.theme["surface"]}" '
                f'stroke-width="2"/>'
            )

    def bar(self, x0, mid, length, thick, color):
        """A horizontal bar from x0: square at the baseline, a 4 px rounded end."""
        r = min(4, length / 2, thick / 2)
        top, bottom, end = mid - thick / 2, mid + thick / 2, x0 + length
        self.add(
            f'<path d="M{x0:.1f},{top:.1f} H{end - r:.1f} Q{end:.1f},{top:.1f} {end:.1f},{top + r:.1f} '
            f'V{bottom - r:.1f} Q{end:.1f},{bottom:.1f} {end - r:.1f},{bottom:.1f} H{x0:.1f} Z" fill="{color}"/>'
        )

    def outline(self, x0, mid, length, thick, color):
        """A dashed bar with nothing in it, for the value of an earlier run."""
        top, bottom, end = mid - thick / 2, mid + thick / 2, x0 + length
        self.add(
            f'<path d="M{x0:.1f},{top + 0.75:.1f} H{end - 4:.1f} '
            f"Q{end - 0.75:.1f},{top + 0.75:.1f} {end - 0.75:.1f},{top + 4:.1f} "
            f"V{bottom - 4:.1f} Q{end - 0.75:.1f},{bottom - 0.75:.1f} "
            f'{end - 4:.1f},{bottom - 0.75:.1f} H{x0:.1f}" fill="none" '
            f'stroke="{color}" stroke-width="1.5" stroke-dasharray="3 3"/>'
        )

    def wash(self, d, color):
        """A fill that fades from the theme's wash opacity at the top to nothing at the baseline."""
        name = f"wash{len(self.defs)}"
        self.defs.append(
            f'<linearGradient id="{name}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{color}" '
            f'stop-opacity="{self.theme["wash"]}"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient>'
        )
        self.add(f'<path d="{d}" fill="url(#{name})"/>')

    def key(self, entries, y=None):
        """A one-line legend above the plot: [(name, color, hollow)]."""
        x, y = self.left, y or self.top - 18
        for name, color, hollow in entries:
            self.dot(x + 4, y - 4, color, r=4.5 if hollow else 5, hollow=hollow)
            self.text(x + 14, y, name, size=12)
            x += 14 + 6.8 * len(name) + 22

    def y_axis(self, ticks, fmt, y_of, label=None):
        """Horizontal hairlines with tick labels on the left. The first tick is the baseline. The axis label sits
        above the tick labels, unrotated."""
        for i, value in enumerate(ticks):
            y = y_of(value)
            self.line(self.left, y, self.right, y, self.theme["baseline" if i == 0 else "grid"])
            self.text(self.left - 10, y + 4, fmt(value), size=11.5, anchor="end", nums=True)
        if label:
            self.text(self.theme["pad"][0], self.top - 18, label, size=11.5)

    def x_axis(self, ticks, fmt, x_of, *, grid, label=None):
        """Tick labels under the plot, with vertical hairlines when grid is set. The axis label is right-aligned below."""
        for i, value in enumerate(ticks):
            x = x_of(value)
            if grid:
                self.line(
                    x, self.top, x, self.bottom, self.theme["baseline" if i == 0 and grid == "baseline" else "grid"]
                )
            self.text(x, self.bottom + 20, fmt(value), size=11.5, anchor="middle", nums=True)
        if label:
            self.text(self.right, self.bottom + 38, label, size=11.5, anchor="end")

    def svg(self):
        theme = self.theme
        card = f'<rect width="{self.width}" height="{self.height}" rx="{theme["radius"]}" fill="{theme["card"]}"/>'
        defs = f"<defs>{''.join(self.defs)}</defs>" if self.defs else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" width="{self.width}" '
            f'height="{self.height}" font-family="{esc(theme["font"])}" role="img" aria-label="{esc(self.title)}">'
            f"<title>{esc(self.title)}</title>{defs}{card}" + "".join(self.parts) + "</svg>\n"
        )


# a scale is a function: give it a value from the data (low to high) and it says where that is in pixels (start to
# stop).
def log_scale(low, high, start, stop):
    return lambda value: start + (stop - start) * math.log(value / low) / math.log(high / low)


def linear_scale(low, high, start, stop):
    return lambda value: start + (stop - start) * (value - low) / (high - low)


def decades(low, high):
    ticks, value = [], low
    while value <= high * 1.0001:  # a bit more than high, because of rounding
        ticks.append(value)
        value *= 10
    return ticks


def linear_ticks(top, most=5):
    """Ticks from 0 at a round step, ending at or above top."""
    for power in range(-3, 8):
        for step in (1, 2, 2.5, 5):
            size = step * 10**power
            if top / size <= most:
                count = math.ceil(top / size - 1e-9)
                return [i * size for i in range(count + 1)]
    raise ValueError(top)


# --- Chart forms ------------------------------------------------------------------------------------------------------


def log_line(theme, title, setup, points, *, x_ticks, y_range, y_fmt, y_label, x_label, labels, width=760):
    """One series on log-log axes: a line through the medians, a min-max whisker at each point, and a wash under it.

    points: [(x, median, low, high)]. labels: {x: (anchor, dx, dy)}, the points whose value is written beside them.
    """
    canvas = Canvas(theme, title, setup, width, 220, left=50, right=40, head=86)
    x_of = log_scale(points[0][0], points[-1][0], canvas.left, canvas.right)
    y_of = log_scale(y_range[0], y_range[1], canvas.bottom, canvas.top)
    canvas.y_axis([tick for tick in decades(y_range[0], y_range[1]) if tick <= y_range[1]], y_fmt, y_of, y_label)
    canvas.x_axis(x_ticks, lambda tick: f"{tick:,}", x_of, grid=False, label=x_label)
    accent = theme["accent"]
    curve = "M" + " L".join(f"{x_of(x):.1f},{y_of(median):.1f}" for x, median, _, _ in points)
    canvas.wash(
        f"{curve} L{canvas.right:.1f},{canvas.bottom:.1f} L{canvas.left:.1f},{canvas.bottom:.1f} Z",
        accent,
    )
    for x, _, low, high in points:
        if high > low:
            canvas.line(x_of(x), y_of(low), x_of(x), y_of(high), accent, width=1.5, opacity=0.4, cap="round")
    canvas.path(curve, accent)
    medians = {}
    for x, median, _, _ in points:
        medians[x] = median
        canvas.dot(x_of(x), y_of(median), accent, r=5 if x in labels else 3.5)
    for x, (anchor, dx, dy) in labels.items():
        value = medians[x]
        label_x, label_y = x_of(x) + dx, y_of(value) + dy
        canvas.text(label_x, label_y, y_fmt(value), size=12.5, color="ink", weight=600, anchor=anchor, nums=True)
    return canvas.svg()


def hbars(theme, title, setup, rows, *, fmt, x_label=None, label_width=150, width=760, row_h=42):
    """Horizontal bars from zero, one per row: [(label, value, accent, show_value, before)].

    value: a number, or (median, min, max) of repeats, drawn as the median with a whisker from min to max.

    accent: draw in the accent color, or grey. before: an earlier value of the same row, drawn as a dashed outline
    behind the bar, or None. show_value: write the value at the bar's end (and at the outline's end if there is one).
    """
    foot = 48 if x_label else 30
    canvas = Canvas(theme, title, setup, width, row_h * len(rows), left=label_width, right=72, head=60, foot=foot)
    spreads = [value if isinstance(value, tuple) else (value, value, value) for _, value, _, _, _ in rows]
    ticks = linear_ticks(max([high for _, _, high in spreads] + [before or 0 for *_, before in rows]))
    x_of = linear_scale(0, ticks[-1], canvas.left, canvas.right)
    canvas.x_axis(ticks, lambda tick: fmt(tick, tick=True), x_of, grid="baseline", label=x_label)
    thick = min(22, row_h * 0.55)
    for i, (label, _, accent, show, before) in enumerate(rows):
        value, low, high = spreads[i]
        mid = canvas.top + row_h * (i + 0.5)
        color = theme["accent"] if accent else theme["grey"]
        canvas.text(canvas.left - 12, mid + 4.5, label, size=13, color="ink", anchor="end")
        if before:
            canvas.outline(canvas.left, mid, x_of(before) - canvas.left, thick, theme["grey"])
        canvas.bar(canvas.left, mid, x_of(value) - canvas.left, thick, color)
        if high > low:
            canvas.line(x_of(low), mid, x_of(high), mid, theme["ink"], width=1.5, opacity=0.55, cap="round")
        if show:
            label_x = max(x_of(value), x_of(high)) + 8
            canvas.text(label_x, mid + 4.5, fmt(value), size=12.5, color="ink", weight=600, nums=True)
            if before:
                canvas.text(x_of(before) + 8, mid + 4.5, fmt(before), size=12.5, weight=400, nums=True)
    return canvas.svg()


# --- Platform's charts ------------------------------------------------------------------------------------------------

# The site's fumadocs neutral theme: the card color, its text colors, and its info blue as the one accent.
FONT = 'Geist, system-ui, -apple-system, "Segoe UI", sans-serif'
THEMES = {
    "light": {
        "font": FONT,
        "title_font": None,
        "title_size": 16,
        "title_weight": 600,
        "pad": (28, 26),
        "card": "#f2f2f2",
        "radius": 12,
        "surface": "#f2f2f2",
        "ink": "#0a0a0a",
        "muted": "#636363",
        "grid": "#e0e0e0",
        "baseline": "#b8b8b8",
        "accent": "#2b7fff",
        "grey": "#b5b5b5",
        "wash": 0.18,
    },
    "dark": {
        "font": FONT,
        "title_font": None,
        "title_size": 16,
        "title_weight": 600,
        "pad": (28, 26),
        "card": "#191919",
        "radius": 12,
        "surface": "#191919",
        "ink": "#ebebeb",
        "muted": "#9a9a9a",
        "grid": "#2b2b2b",
        "baseline": "#4d4d4d",
        "accent": "#51a2ff",
        "grey": "#525252",
        "wash": 0.24,
    },
}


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


def rounded(ms):
    """A time in ms with no more digits than a reader needs: 30 ms, 815 ms, 2.6 s, 10 s."""
    if ms >= 1000:
        seconds = ms / 1000
        return f"{seconds:.0f} s" if seconds == round(seconds) else f"{seconds:.1f} s"
    return f"{ms:.0f} ms"


def seconds(value, tick=False):
    """A time in seconds: 1.48 s, 12.3 s, and only the number on the axis."""
    if tick:
        return f"{value:g}"
    return f"{value:.2f} s" if value < 10 else f"{value:.1f} s"


def scaling():
    p95 = load_rows(RESULTS / "load-people" / "results.jsonl", "p95_ms")
    people = sorted(clients for _, _, clients in p95)
    points = [(clients, *p95["cache", "mixed_90_10", clients]) for clients in people]
    # the most users before the p95 passes a second
    limit = max(clients for clients, median, _, _ in points if median < 1000)
    highest = max(high for _, _, _, high in points)
    return lambda theme: log_line(
        theme,
        "p95 latency vs. concurrent users",
        "Single server (gunicorn, 1 worker × 8 threads), 90% reads / 10% writes, 10 s mean think time, median of 3 runs.",
        points,
        x_ticks=[clients for clients in people if math.log2(clients / people[0]).is_integer()],
        y_range=(10 ** math.floor(math.log10(min(low for _, _, low, _ in points))), highest * 1.3),
        y_fmt=rounded,
        y_label="p95 latency",
        x_label="concurrent users",
        labels={people[0]: ("start", 0, -14), limit: ("end", -14, -8), people[-1]: ("end", -4, 24)},
    )


def migration():
    rows = []
    for name in ("prodlike", "x10", "x100"):
        folder = RESULTS / f"migration-{name}"
        walls = [float((folder / f"time-{i}.txt").read_text().split()[1]) for i in (1, 2, 3)]
        checks = [json.loads((folder / f"checksum-{i}.json").read_text()) for i in (0, 1, 2, 3)]
        if not all(check["all_match"] for check in checks):
            raise SystemExit(f"migration-{name}: a checksum run did not match, so the chart title would be false")
        rows.append((f"{checks[0]['rows_compared']:,} rows", spread(walls), True, True, None))
    return lambda theme: hbars(
        theme,
        "SQLite to Postgres migration: copy time by database size",
        "deploy/copy_sqlite_to_postgres.py, 8 cores, all 51 tables, every row verified by checksum, median of 3 runs.",
        rows,
        fmt=seconds,
        x_label="seconds",
        label_width=110,
    )


def agent_cost():
    listing = json.loads((RESULTS / "surface-main" / "tool_listing.json").read_text())
    rows = [
        (f"Layered, {listing['listed_tools']} tools", listing["listed_tokens_est"], True, True, None),
        (f"Flat, {listing['flat_tools']} tools", listing["flat_tokens_est"], False, True, None),
    ]
    return lambda theme: hbars(
        theme,
        "Agent tool-list size per request (tokens)",
        "One token with every scope, estimated as bytes / 4.",
        rows,
        fmt=lambda value, tick=False: f"{value:,.0f}",
        x_label="tokens",
        label_width=130,
    )


CHARTS = {
    "scaling": scaling,
    "migration": migration,
    "agent-cost": agent_cost,
}


if __name__ == "__main__":
    main()
