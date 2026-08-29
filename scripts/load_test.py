"""Small bounded read-only HTTP load check for local development."""

import argparse
import asyncio
import statistics
import time
from urllib.parse import urlparse

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:18001/api/v1/health")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--allow-nonlocal", action="store_true")
    return parser.parse_args()


async def run(args: argparse.Namespace) -> None:
    parsed = urlparse(args.url)
    if not args.allow_nonlocal and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Refusing non-local URL without --allow-nonlocal.")
    if args.requests < 1 or args.concurrency < 1:
        raise SystemExit("Requests and concurrency must be positive.")
    semaphore = asyncio.Semaphore(args.concurrency)
    durations: list[float] = []
    errors = 0

    async with httpx.AsyncClient(timeout=args.timeout) as client:
        async def request() -> None:
            nonlocal errors
            async with semaphore:
                started = time.perf_counter()
                try:
                    response = await client.get(args.url)
                    if response.status_code >= 400:
                        errors += 1
                except httpx.HTTPError:
                    errors += 1
                finally:
                    durations.append((time.perf_counter() - started) * 1000)

        await asyncio.gather(*(request() for _ in range(args.requests)))

    durations.sort()
    percentile = lambda value: durations[min(len(durations) - 1, int(len(durations) * value))]
    print(
        f"requests={args.requests} concurrency={args.concurrency} errors={errors} "
        f"error_rate={errors / args.requests:.3f} "
        f"p50_ms={percentile(0.50):.1f} p95_ms={percentile(0.95):.1f} "
        f"p99_ms={percentile(0.99):.1f} mean_ms={statistics.mean(durations):.1f}"
    )


if __name__ == "__main__":
    asyncio.run(run(parse_args()))
