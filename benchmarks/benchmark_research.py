"""python -m benchmarks.benchmark_research --mode mocked

Live mode is serial only, requires --allow-live, defaults to one request, and
is capped at three requests per invocation. Never run against production by default.
"""
import argparse
import asyncio
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import platform
import statistics
import time
import httpx
import psutil
from benchmarks.evaluation import completed, inspect_report

HERE = Path(__file__).resolve().parent

def percentile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered)-1)*p
    lo, hi = math.floor(index), math.ceil(index)
    return ordered[lo] + (ordered[hi]-ordered[lo])*(index-lo)

async def measure(client, concurrency, count, interval, timeout, mode):
    records = []
    process = psutil.Process()
    peak_rss = process.memory_info().rss
    stop = asyncio.Event()
    async def sample():
        nonlocal peak_rss
        while not stop.is_set():
            peak_rss = max(peak_rss, process.memory_info().rss)
            await asyncio.sleep(.01)
    async def worker(worker_id):
        for i in range(worker_id, count, concurrency):
            if interval and i:
                await asyncio.sleep(interval)
            start = time.perf_counter()
            record = {'id':i, 'success':False}
            try:
                # wait_for enforces a total deadline even for ASGITransport.
                response = await asyncio.wait_for(client.post('/api/v1/research/', json={
                    'query':'Research Apple financial performance and risks', 'company_symbol':'AAPL'}), timeout)
                payload = response.json()
                record.update(http_status=response.status_code,
                              api_status=payload.get('status'),
                              success=response.is_success and completed(payload),
                              quality=inspect_report(payload.get('final_report'),
                                  ['https://example.com/synthetic-financial-fixture'] if mode == 'mocked' else []))
                # Do not persist provider exception bodies or credentials.
                if not record['success']:
                    record['failure_category'] = 'http_or_incomplete_report'
            except Exception as exc:
                record['failure_category'] = type(exc).__name__
            record['latency_seconds'] = time.perf_counter()-start
            records.append(record)
    cpu_before = process.cpu_times()
    start = time.perf_counter()
    sampler = asyncio.create_task(sample())
    await asyncio.gather(*(worker(i) for i in range(concurrency)))
    elapsed = time.perf_counter()-start
    stop.set()
    await sampler
    cpu_after = process.cpu_times()
    cpu = cpu_after.user + cpu_after.system - cpu_before.user - cpu_before.system
    successes = [r for r in records if r['success']]
    latency = [r['latency_seconds'] for r in records]
    return {'mode':mode, 'concurrency':concurrency, 'requests':count,
            'wall_seconds':elapsed, 'successful_reports':len(successes),
            'success_percent':len(successes)/count*100, 'failure_percent':(count-len(successes))/count*100,
            'mean_latency_seconds':statistics.mean(latency),
            'median_latency_seconds':statistics.median(latency),
            'p95_latency_seconds':percentile(latency,.95), 'p99_latency_seconds':percentile(latency,.99),
            'mean_completed_report_seconds':statistics.mean([r['latency_seconds'] for r in successes]) if successes else None,
            'completed_reports_per_minute':len(successes)/elapsed*60,
            'process_sampled_peak_rss_mib':peak_rss/1024**2,
            'process_cpu_seconds':cpu, 'process_cpu_percent_one_core':cpu/elapsed*100,
            'resource_scope':'client and app in same process' if mode == 'mocked' else 'benchmark client only; server unmeasured',
            'time_to_first_event_seconds':None, 'ttfe_reason':'Active API is non-streaming JSON',
            'records':sorted(records,key=lambda r:r['id'])}

async def run(args):
    if args.mode == 'live':
        if not args.allow_live or not args.base_url:
            raise SystemExit('Live mode requires --allow-live and --base-url. Maximum concurrency is 1.')
        if args.requests > 3 or args.interval < 10:
            raise SystemExit('Live mode capped at 3 requests with at least 10 seconds between requests.')
        context = nullcontext(None)
        levels = [1]
    else:
        from benchmarks.harness import offline
        context = offline(delay=args.mock_delay)
        levels = [1,3,5,10]
    with context as env:
        transport = httpx.ASGITransport(app=env.app) if env else None
        async with httpx.AsyncClient(transport=transport, base_url=args.base_url or 'http://offline',
                                     timeout=args.timeout, follow_redirects=False) as client:
            if env:
                warmup = await client.post('/api/v1/research/',json={'query':'Warmup Apple research'})
                if not completed(warmup.json()):
                    raise RuntimeError('Warmup did not produce a structurally complete report')
            results = [await measure(client,c,args.requests, args.interval if not env else 0,
                                     args.timeout,args.mode) for c in levels]
    result = {'timestamp_utc':datetime.now(timezone.utc).isoformat(),
              'python':platform.python_version(), 'platform':platform.platform(),
              'logical_cpu_count':psutil.cpu_count(), 'mode':args.mode,
              'mock_delay_seconds_per_async_provider_call':args.mock_delay if env else None,
              'warmup_requests_excluded':1 if env else 0,
              'quantile_method':'linear interpolation over all request latencies, including failures',
              'scope':'In-process ASGI; real graph/nodes, synthetic providers' if env else 'HTTP to separately running server; real providers',
              'versions':{p:importlib.metadata.version(p) for p in ['fastapi','starlette','httpx','langgraph','langchain-core','pytest','psutil']},
              'source_sha256':{str(p.relative_to(HERE.parent)):hashlib.sha256(p.read_bytes()).hexdigest()
                               for folder in [HERE.parent/'backend'/'app',HERE]
                               for p in sorted(folder.rglob('*.py'))},
              'financial_accuracy':None, 'live_citation_validity':None, 'runs':results}
    output = Path(args.output or HERE/('benchmark_results.json' if env else 'live_benchmark_results.json'))
    output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    for r in results:
        print(f"{args.mode} concurrency={r['concurrency']} n={r['requests']} success={r['success_percent']:.1f}% "
              f"mean={r['mean_latency_seconds']:.4f}s p95={r['p95_latency_seconds']:.4f}s "
              f"completed/min={r['completed_reports_per_minute']:.2f}")
    print(f'Evidence saved: {output}')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['mocked','live'],default='mocked')
    parser.add_argument('--allow-live',action='store_true')
    parser.add_argument('--base-url')
    parser.add_argument('--requests',type=int,default=None)
    parser.add_argument('--interval',type=float,default=10)
    parser.add_argument('--timeout',type=float,default=180)
    parser.add_argument('--mock-delay',type=float,default=.01)
    parser.add_argument('--output')
    args = parser.parse_args()
    args.requests = args.requests if args.requests is not None else (1 if args.mode == 'live' else 100)
    if args.requests < 1 or args.timeout <= 0 or args.mock_delay < 0:
        parser.error('requests and timeout must be positive; mock-delay must be nonnegative')
    asyncio.run(run(args))

if __name__ == '__main__':
    main()
