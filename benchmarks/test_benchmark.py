import asyncio
import httpx
import pytest
from benchmarks.benchmark_research import percentile, measure
from benchmarks.evaluate_reports import evaluate

def test_percentiles_include_interpolation():
    assert percentile([1,2,3,4,5], .5) == 3
    assert percentile([1,2,3,4,5], .95) == pytest.approx(4.8)
    assert percentile([], .99) is None

def test_benchmark_rejects_http_200_error_report():
    async def run():
        transport = httpx.MockTransport(lambda _: httpx.Response(200,json={'status':'success','final_report':'Failed to generate report'}))
        async with httpx.AsyncClient(transport=transport,base_url='http://fixture') as client:
            return await measure(client, 1, 3, 0, 1, 'mocked')
    result = asyncio.run(run())
    assert result['successful_reports'] == 0 and result['failure_percent'] == 100
    assert result['completed_reports_per_minute'] == 0

def test_benchmark_total_deadline():
    async def slow(request):
        await asyncio.sleep(1)
        return httpx.Response(200,json={})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(slow),base_url='http://fixture') as client:
            return await measure(client,1,1,0,.01,'mocked')
    assert asyncio.run(run())['records'][0]['failure_category'] == 'TimeoutError'

def test_empty_evaluation_never_claims_accuracy():
    result = evaluate({'questions':[], 'financial_references':[]}, [])
    assert result['numeric_accuracy'] is None and result['ticker_accuracy'] is None
