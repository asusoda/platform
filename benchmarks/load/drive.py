"""A closed-loop HTTP load generator: C clients, each sends its next request when the last one answers.

    uv run python benchmarks/load/drive.py --mix scenario.json --concurrency 32 --duration 20 --warmup 5 --procs 4

With --think MIN MAX, each client is a person browsing: after each answer it waits a random time from MIN to MAX
seconds before the next request, and it sends its first request at a random time in the first MAX seconds, so the
people do not all start at once. Each of its requests then opens a new connection.

scenario.json is a list of {"weight", "method", "url", "headers", "json"}; each request picks one by weight. The
clients are spread over --procs processes (aiohttp, keep-alive). Latency is measured from send to the full body.
Requests during the warm-up are not counted. Prints one JSON line: requests, rps, errors by status, p50/p95/p99/max ms.
"""

# closed loop = a client waits for its answer before it asks again. so if the server gets slow, we also send less.
# thats how a real browser acts, but it also means this will not show you what happens when requests pile up.

import argparse
import asyncio
import json
import multiprocessing as mp
import random
import time

import aiohttp


async def client(session, mix, weights, until_warm, until_end, out, rnd, think):
    if think:
        await asyncio.sleep(rnd.uniform(0, think[1]))
    while time.perf_counter() < until_end:
        r = rnd.choices(mix, weights)[0]
        t0 = time.perf_counter()
        try:
            async with session.request(r["method"], r["url"], headers=r.get("headers"), json=r.get("json")) as resp:
                await resp.read()
                status = resp.status
        except Exception as error:  # noqa: BLE001 - a failed request is counted, not raised
            status = type(error).__name__
        t1 = time.perf_counter()
        # the first seconds are cold (empty caches, new connections), so they dont count.
        if t0 >= until_warm and t1 <= until_end:
            out.append((t1 - t0, status))
        if think:
            await asyncio.sleep(min(rnd.uniform(*think), max(0.0, until_end - time.perf_counter())))


async def run(mix, n, warmup, duration, seed, think):
    weights = [m.get("weight", 1) for m in mix]
    start = time.perf_counter()
    until_warm, until_end = start + warmup, start + warmup + duration
    out: list = []
    # A person's next request comes after the server has closed the idle connection (gunicorn keeps it 2 s), so with a
    # think time each request opens a new connection, as a browser would. Reusing the closed one fails on the client.
    conn = aiohttp.TCPConnector(limit=0, force_close=bool(think))
    async with aiohttp.ClientSession(connector=conn, timeout=aiohttp.ClientTimeout(total=120)) as s:
        await asyncio.gather(
            *(
                client(s, mix, weights, until_warm, until_end, out, random.Random(seed * 1000 + i), think)  # nosec B311 - seeded load mix, not security
                for i in range(n)
            )
        )
    return out


def worker(args):
    mix, n, warmup, duration, seed, think = args
    return asyncio.run(run(mix, n, warmup, duration, seed, think))


# p95 = sort all the times, take the one at 95% of the way. so 95 of 100 requests were at least that fast. the
# average would hide the slow ones.
def pct(sorted_ms, q):
    return sorted_ms[min(len(sorted_ms) - 1, int(q * len(sorted_ms)))] if sorted_ms else None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mix", required=True)
    p.add_argument("--concurrency", type=int, required=True)
    p.add_argument("--duration", type=float, default=20)
    p.add_argument("--warmup", type=float, default=5)
    p.add_argument("--procs", type=int, default=4)
    p.add_argument(
        "--think", type=float, nargs=2, metavar=("MIN", "MAX"), help="seconds a person waits between requests"
    )
    p.add_argument("--label", default="")
    a = p.parse_args()
    mix = json.load(open(a.mix))
    procs = min(a.procs, a.concurrency)
    split = [a.concurrency // procs + (1 if i < a.concurrency % procs else 0) for i in range(procs)]
    with mp.Pool(procs) as pool:
        parts = pool.map(worker, [(mix, n, a.warmup, a.duration, index + 1, a.think) for index, n in enumerate(split)])
    samples = [s for part in parts for s in part]
    ok = sorted(1000 * t for t, st in samples if isinstance(st, int) and st < 400)
    errors: dict = {}
    for _, st in samples:
        if not (isinstance(st, int) and st < 400):
            errors[str(st)] = errors.get(str(st), 0) + 1
    print(
        json.dumps(
            {
                "label": a.label,
                "concurrency": a.concurrency,
                "think_s": a.think,
                "duration_s": a.duration,
                "requests": len(samples),
                "ok": len(ok),
                "rps_ok": round(len(ok) / a.duration, 1),
                "errors": errors,
                "p50_ms": round(pct(ok, 0.50), 2) if ok else None,
                "p95_ms": round(pct(ok, 0.95), 2) if ok else None,
                "p99_ms": round(pct(ok, 0.99), 2) if ok else None,
                "max_ms": round(ok[-1], 2) if ok else None,
            }
        )
    )


if __name__ == "__main__":
    main()
