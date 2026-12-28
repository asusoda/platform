"""Summarize results.jsonl of a load run: per variant, scenario and concurrency, the median of the repeats and
the spread (min to max) of throughput and latency percentiles, as a Markdown table.

    python3 benchmarks/load/summarize.py results.jsonl
"""

# one run can be lucky. so every setup runs a few times, we show the middle one, and next to it the min and the max
# so you can see how much it jumps around.

import json
import statistics
import sys
from collections import defaultdict

HEADER = """\
| variant | scenario | clients | runs | req/s median (min-max) | p50 ms | p95 ms | p99 ms (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |"""


def main():
    print(HEADER)
    for (variant, scenario, clients), runs in sorted(read_runs(sys.argv[1]).items()):
        errors = sum(sum(run["errors"].values()) for run in runs)
        cells = [
            variant,
            scenario,
            clients,
            len(runs),
            spread(runs, "rps_ok"),
            f"{statistics.median(values(runs, 'p50_ms')):.1f}",
            f"{statistics.median(values(runs, 'p95_ms')):.1f}",
            spread(runs, "p99_ms"),
            errors,
        ]
        print("| " + " | ".join(str(cell) for cell in cells) + " |")


def read_runs(path: str) -> dict[tuple, list[dict]]:
    """The runs of each (variant, scenario, clients)."""
    groups = defaultdict(list)
    with open(path) as file:
        for line in file:
            run = json.loads(line)
            variant, scenario, _ = run["label"].split("/")
            groups[(variant, scenario, run["concurrency"])].append(run)
    return groups


def values(runs: list[dict], metric: str) -> list[float]:
    # a run where every request failed has no latency at all
    return [run[metric] for run in runs if run[metric] is not None]


def spread(runs: list[dict], metric: str) -> str:
    """The median, and the min and max in brackets."""
    found = values(runs, metric)
    return f"{statistics.median(found):.1f} ({min(found):.1f}-{max(found):.1f})"


if __name__ == "__main__":
    main()
