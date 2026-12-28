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


def main():
    groups = defaultdict(list)
    for line in open(sys.argv[1]):
        r = json.loads(line)
        variant, scenario, _ = r["label"].split("/")
        groups[(variant, scenario, r["concurrency"])].append(r)
    print(
        "| variant | scenario | clients | runs | req/s median (min-max) | p50 ms | p95 ms | p99 ms (min-max) | errors |"
    )
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for (variant, scenario, c), rows in sorted(groups.items()):
        rps = [r["rps_ok"] for r in rows]
        p99 = [r["p99_ms"] for r in rows if r["p99_ms"] is not None]
        med = lambda k, rows=rows: statistics.median(r[k] for r in rows if r[k] is not None)  # noqa: E731
        errors = sum(sum(r["errors"].values()) for r in rows)
        print(
            f"| {variant} | {scenario} | {c} | {len(rows)} | {statistics.median(rps):.1f} ({min(rps):.1f}-{max(rps):.1f}) "
            f"| {med('p50_ms'):.1f} | {med('p95_ms'):.1f} | {statistics.median(p99):.1f} ({min(p99):.1f}-{max(p99):.1f}) "
            f"| {errors} |"
        )


if __name__ == "__main__":
    main()
