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
import multiprocessing
import random
import time
from dataclasses import dataclass

import aiohttp

REQUEST_TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class Load:
    """The work of one process: how many clients, for how long, and what they send."""

    mix: list[dict]
    clients: int
    warmup: float
    duration: float
    seed: int
    think: list[float] | None  # the shortest and longest wait between two requests, or None for no wait


def main():
    args = parse_args()
    with open(args.mix) as file:
        mix = json.load(file)
    process_count = min(args.procs, args.concurrency)
    loads = []
    for index in range(process_count):
        # 10 clients on 4 processes -> 3, 3, 2, 2
        clients = args.concurrency // process_count + (1 if index < args.concurrency % process_count else 0)
        loads.append(Load(mix, clients, args.warmup, args.duration, index + 1, args.think))
    with multiprocessing.Pool(process_count) as pool:
        parts = pool.map(run_process, loads)
    samples = [sample for part in parts for sample in part]
    print(json.dumps(summarize(samples, args)))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mix", required=True)
    parser.add_argument("--concurrency", type=int, required=True)
    parser.add_argument("--duration", type=float, default=20)
    parser.add_argument("--warmup", type=float, default=5)
    parser.add_argument("--procs", type=int, default=4)
    parser.add_argument(
        "--think", type=float, nargs=2, metavar=("MIN", "MAX"), help="seconds a person waits between requests"
    )
    parser.add_argument("--label", default="")
    return parser.parse_args()


# One process and its clients


def run_process(load: Load) -> list[tuple]:
    return asyncio.run(run_clients(load))


async def run_clients(load: Load) -> list[tuple]:
    """Run the clients until the time is over. Returns a (seconds, status) sample for each counted request."""
    start = time.perf_counter()
    until_warm = start + load.warmup
    until_end = until_warm + load.duration
    samples: list[tuple] = []
    # A person's next request comes after the server has closed the idle connection (gunicorn keeps it 2 s), so with a
    # think time each request opens a new connection, as a browser would. Reusing the closed one fails on the client.
    connector = aiohttp.TCPConnector(limit=0, force_close=bool(load.think))
    timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        clients = []
        for number in range(load.clients):
            rng = random.Random(load.seed * 1000 + number)  # nosec B311 - seeded load mix, not security
            clients.append(run_client(session, load, rng, until_warm, until_end, samples))
        await asyncio.gather(*clients)
    return samples


async def run_client(session, load: Load, rng: random.Random, until_warm: float, until_end: float, samples: list):
    """Send one request after the other, each picked by weight, and add a sample for each one that counts."""
    weights = [request.get("weight", 1) for request in load.mix]
    if load.think:
        await asyncio.sleep(rng.uniform(0, load.think[1]))
    while time.perf_counter() < until_end:
        request = rng.choices(load.mix, weights)[0]
        sent_at = time.perf_counter()
        status = await send(session, request)
        answered_at = time.perf_counter()
        # the first seconds are cold (empty caches, new connections), so they dont count.
        if sent_at >= until_warm and answered_at <= until_end:
            samples.append((answered_at - sent_at, status))
        if load.think:
            seconds_left = max(0.0, until_end - time.perf_counter())
            await asyncio.sleep(min(rng.uniform(*load.think), seconds_left))


async def send(session, request: dict) -> int | str:
    """The status of the answer after its full body, or the name of the error."""
    try:
        async with session.request(
            request["method"], request["url"], headers=request.get("headers"), json=request.get("json")
        ) as response:
            await response.read()
            return response.status
    except Exception as error:  # noqa: BLE001 - a failed request is counted, not raised
        return type(error).__name__


# The report


def summarize(samples: list[tuple], args: argparse.Namespace) -> dict:
    latencies_ms = []
    errors: dict[str, int] = {}
    for seconds, status in samples:
        if isinstance(status, int) and status < 400:
            latencies_ms.append(1000 * seconds)
        else:
            errors[str(status)] = errors.get(str(status), 0) + 1
    latencies_ms.sort()
    return {
        "label": args.label,
        "concurrency": args.concurrency,
        "think_s": args.think,
        "duration_s": args.duration,
        "requests": len(samples),
        "ok": len(latencies_ms),
        "rps_ok": round(len(latencies_ms) / args.duration, 1),
        "errors": errors,
        "p50_ms": percentile(latencies_ms, 0.50),
        "p95_ms": percentile(latencies_ms, 0.95),
        "p99_ms": percentile(latencies_ms, 0.99),
        "max_ms": percentile(latencies_ms, 1),
    }


# p95 = sort all the times, take the one at 95% of the way. so 95 of 100 requests were at least that fast. the
# average would hide the slow ones.
def percentile(sorted_values: list[float], share: float) -> float | None:
    if not sorted_values:
        return None
    index = min(len(sorted_values) - 1, int(share * len(sorted_values)))
    return round(sorted_values[index], 2)


if __name__ == "__main__":
    main()
