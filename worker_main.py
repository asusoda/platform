"""Run the background job worker.

Runs every job modules declare in their jobs.py, including periodic ones, with retries and run
history in the procrastinate_jobs table. One process runs two worker loops: the default queue with
WORKER_CONCURRENCY jobs at a time, and the heavy queue with WORKER_HEAVY_CONCURRENCY, so long
crawls cannot take every slot from the light jobs. SIGTERM and SIGINT stop both loops and let the
running jobs end.
"""

# the api should answer fast. crawling 500 pages is not fast. so the api only writes "please do this" in a table,
# and this process picks it up and does it.

import asyncio
import signal
import sys

from core import jobs
from core.config import config
from core.log import get_logger, init_sentry
from modules.dashboard import errors as error_alerts
from modules.manifest import load_jobs

logger = get_logger(__name__)


async def run(concurrency: dict[str, int]) -> None:
    app = jobs.procrastinate_app()
    async with app.open_async():
        # two loops, not one. why? if one org starts a few long crawls, they would take every slot, and a simple
        # "send this alert" waits an hour. with its own lane for heavy jobs the light ones always get through.
        workers = [
            asyncio.create_task(
                app.run_worker_async(queues=[queue], concurrency=slots, name=queue, install_signal_handlers=False),
                name=f"worker-{queue}",
            )
            for queue, slots in concurrency.items()
        ]
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, lambda: [worker.cancel() for worker in workers])
        results = await asyncio.gather(*workers, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                raise result
    logger.info("job worker stopped")


def main() -> int:
    init_sentry(config.SENTRY, "worker")
    error_alerts.setup("worker")
    try:
        concurrency = jobs.worker_concurrency()
    except ValueError as error:
        logger.error("job worker not started: %s", error)
        return 1
    load_jobs()
    logger.info(
        "Starting job worker concurrency=%s heavy_concurrency=%s jobs=%s",
        concurrency[jobs.DEFAULT_QUEUE],
        concurrency[jobs.HEAVY_QUEUE],
        ",".join(sorted(jobs.JOBS)),
    )
    asyncio.run(run(concurrency))
    return 0


if __name__ == "__main__":
    sys.exit(main())
