import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
import pytest

@pytest.mark.parametrize('error', [RuntimeError('401 invalid fixture key'), RuntimeError('429 RESOURCE_EXHAUSTED'), TimeoutError('fixture timeout'), ValueError('malformed response')])
def test_router_failures_stop_graph(env, error):
    from app.graph.workflow import create_research_graph
    env.llm.gemini_client.ainvoke_structured.side_effect = error
    state = asyncio.run(create_research_graph().ainvoke({'query':'Research Apple'}))
    assert state['current_research_step'] == 'router_failed'
    env.llm.gemini_client.ainvoke.assert_not_called()

@pytest.mark.xfail(raises=AssertionError, reason='Caught provider failure is returned as API status success')
def test_invalid_key_not_reported_as_success(client, env):
    env.llm.gemini_client.ainvoke_structured.side_effect = RuntimeError('401 invalid fixture key')
    assert client.post('/api/v1/research/', json={'query':'Research Apple'}).json()['status'] == 'error'

@pytest.mark.parametrize('structured', [False, True])
def test_real_key_rotator_handles_429(env, structured):
    cls = env.llm.GeminiLLMClientRotator
    rotator = cls.__new__(cls)
    first = SimpleNamespace(ainvoke=AsyncMock(side_effect=RuntimeError('429 retry in: 1s')))
    second = SimpleNamespace(ainvoke=AsyncMock(return_value='ok'))
    first.with_structured_output = lambda _: first
    second.with_structured_output = lambda _: second
    rotator.clients, rotator._exhausted_until = [first, second], {}
    operation = rotator.ainvoke_structured([], object) if structured else rotator.ainvoke([])
    assert asyncio.run(operation) == 'ok'
    assert 0 in rotator._exhausted_until
    assert first.ainvoke.await_count == second.ainvoke.await_count == 1

def test_rotator_does_not_retry_invalid_key(env):
    rotator = env.llm.GeminiLLMClientRotator.__new__(env.llm.GeminiLLMClientRotator)
    failed = AsyncMock(side_effect=RuntimeError('401 invalid fixture key'))
    rotator.clients, rotator._exhausted_until = [SimpleNamespace(ainvoke=failed)], {}
    with pytest.raises(RuntimeError, match='401'):
        asyncio.run(rotator.ainvoke([]))
    assert failed.await_count == 1

@pytest.mark.parametrize('response', [{}, None, [], {'error':'provider failed'}])
def test_finance_missing_or_malformed_data_does_not_crash(env, monkeypatch, response):
    from app.agents.nodes import finance
    monkeypatch.setattr(finance,'get_company_info',lambda _: response)
    result = asyncio.run(finance.finance_node({'company_symbol':'INVALID_FIXTURE'}))
    assert result['current_research_step'] == 'finance_completed'

def test_finance_timeout_is_preserved(env, monkeypatch):
    from app.agents.nodes import finance
    monkeypatch.setattr(finance,'get_company_info', Mock(side_effect=TimeoutError('fixture timeout')))
    assert 'error' in asyncio.run(finance.finance_node({'company_symbol':'AAPL'}))['financial_data']

@pytest.mark.xfail(raises=AssertionError, reason='Truthy error dictionaries from market_data are mistaken for valid data')
def test_finance_error_dictionary_is_preserved(env, monkeypatch):
    from app.agents.nodes import finance
    monkeypatch.setattr(finance,'get_company_info', lambda _: {'error':'fixture timeout'})
    assert 'error' in asyncio.run(finance.finance_node({'company_symbol':'AAPL'}))['financial_data']

def test_partial_search_failure_allows_remaining_sources(env):
    from app.agents.nodes.researcher_analyst import researcher_analyst_node
    env.search.tavily_search_tool.search.side_effect = [TimeoutError('fixture'),
        [SimpleNamespace(url='https://example.com/remaining', content='Synthetic passage')]]
    result = asyncio.run(researcher_analyst_node({'query':'fixture','next_search_queries':['one','two']}))
    assert result['search_history'] == [{'query':'two','url':'https://example.com/remaining'}]

def test_rag_query_failure_fallback(env):
    env.store.as_retriever.return_value.invoke.side_effect = TimeoutError('fixture')
    assert env.retriever.retrieve_financial_context('query') == ('No local RAG context available.', [])

@pytest.mark.xfail(raises=RuntimeError, reason='Vectorstore initialization errors occur outside retrieval try/except')
def test_rag_initialization_failure_fallback(env, monkeypatch):
    monkeypatch.setattr(env.retriever,'get_vectorstore',Mock(side_effect=RuntimeError('fixture DB unavailable')))
    assert env.retriever.retrieve_financial_context('query')[1] == []

def test_stream_helper_interruption_before_provider_work(env):
    from app.services.fast_research import stream_fast_research
    async def interrupt():
        stream = stream_fast_research('Research Apple')
        assert json.loads(await anext(stream))['type'] == 'update'
        await stream.aclose()
    asyncio.run(interrupt())
    env.llm.gemini_client.ainvoke_structured.assert_not_called()

def test_stream_helper_error_event(env):
    from app.services.fast_research import stream_fast_research
    env.llm.gemini_client.ainvoke_structured.side_effect = TimeoutError('fixture')
    async def consume():
        return [json.loads(e) async for e in stream_fast_research('Research Apple')]
    events = asyncio.run(consume())
    assert [e['type'] for e in events] == ['update','error']

def test_concurrent_requests_complete(env):
    import httpx
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=env.app), base_url='http://offline') as client:
            responses = await asyncio.gather(*[client.post('/api/v1/research/', json={'query':f'Research fixture {i}'}) for i in range(10)])
            return [r.json() for r in responses]
    results = asyncio.run(run())
    assert all(r['status'] == 'success' for r in results)
    assert env.llm.gemini_client.ainvoke_structured.await_count == 10

def test_offline_guard_rejects_application_connections(env):
    import socket
    with socket.socket() as sock, pytest.raises(AssertionError, match='Offline'):
        sock.connect(('127.0.0.1', 8001))

def test_invalid_company_with_no_ticker_skips_financial_api(env):
    from app.agents.nodes.finance import finance_node
    result = asyncio.run(finance_node({'query':'Research invented company ZXQFIXTURE','extracted_ticker':'NONE'}))
    assert result['financial_data'] == {} and result['ticker'] == 'NONE'
    env.market.yf.Ticker.assert_not_called()

def test_real_search_adapter_normalizes_results(env):
    tool = env.search.TavilySearchTool()
    tool.client = SimpleNamespace(search=AsyncMock(return_value={'results':[
        {'title':'fixture','url':'https://example.com','content':'fixture passage'}]}))
    result = asyncio.run(tool.search('fixture'))
    assert result[0].url == 'https://example.com' and result[0].content == 'fixture passage'

def test_real_search_adapter_retries_malformed_response(env):
    from tenacity import wait_none
    tool = env.search.TavilySearchTool()
    tool.client = SimpleNamespace(search=AsyncMock(return_value=None))
    operation = tool.search.retry_with(wait=wait_none())
    with pytest.raises(AttributeError):
        asyncio.run(operation(tool,'fixture'))
    assert tool.client.search.await_count == 3

@pytest.mark.xfail(raises=AssertionError, reason='Sector heuristic incorrectly tries Indian suffixes for US IT companies')
def test_us_it_company_keeps_us_ticker(env):
    from app.agents.nodes.finance import finance_node
    assert asyncio.run(finance_node({'company_symbol':'MSFT','sector_classification':'IT'}))['ticker'] == 'MSFT'
