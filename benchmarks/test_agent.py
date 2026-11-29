import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from benchmarks.harness import REPORT, SOURCE
from benchmarks.evaluation import inspect_report

def test_graph_transition_order_and_sources(env):
    from app.graph.workflow import create_research_graph
    async def collect():
        return [event async for event in create_research_graph().astream(
            {'query':'Research Apple', 'search_history':[], 'findings':[]}, stream_mode='updates')]
    events = asyncio.run(collect())
    assert [next(iter(e)) for e in events] == ['router_planner', 'finance', 'researcher_analyst', 'reporter']
    result = events[-1]['reporter']
    assert result['current_research_step'] == 'generation_complete'
    quality = inspect_report(result['final_report'], [SOURCE])
    assert quality['complete'] and quality['citation_provenance_fraction'] == 1
    assert SOURCE in env.llm.gemini_client.ainvoke.call_args.args[0][-1].content

def test_rejection_short_circuits(env):
    from app.graph.workflow import create_research_graph
    env.llm.gemini_client.ainvoke_structured.return_value = SimpleNamespace(
        is_finance_query=False, sector='Rejected', ticker='NONE', search_queries=[])
    env.llm.gemini_client.ainvoke_structured.side_effect = None
    state = asyncio.run(create_research_graph().ainvoke({'query':'Bake cookies'}))
    assert state['sector_classification'] == 'Rejected'
    env.llm.gemini_client.ainvoke.assert_not_called()

@pytest.mark.parametrize('ticker', ['AAPL', 'MSFT', 'INFY.NS', 'HDFCBANK.NS'])
def test_router_preserves_provider_ticker(env, ticker):
    from app.agents.nodes.router_planner import router_planner_node
    env.llm.gemini_client.ainvoke_structured.side_effect = None
    env.llm.gemini_client.ainvoke_structured.return_value = SimpleNamespace(
        is_finance_query=True, sector='Technology', ticker=ticker, search_queries=['q'])
    assert asyncio.run(router_planner_node({'query':'fixture'}))['extracted_ticker'] == ticker

def test_rag_filter_and_source_format(env):
    env.store.as_retriever.return_value.invoke.return_value = [SimpleNamespace(
        page_content='Synthetic relevant passage', metadata={'source_file':'fixture.pdf','page':3})]
    context, sources = env.retriever.retrieve_financial_context('revenue', 'infy.ns', top_k=2)
    assert 'Synthetic relevant passage' in context
    assert sources == ['Internal Document: fixture.pdf (Page 3)']
    assert env.store.as_retriever.call_args.kwargs['search_kwargs'] == {'k':2,'filter':{'ticker':'INFY.NS'}}

def test_report_checker_rejects_incomplete_and_invented_citation():
    assert not inspect_report('Failed to generate report')['complete']
    assert not inspect_report(REPORT.replace('- Data not available.', ''))['complete']
    assert inspect_report(REPORT, [])['unsupported_urls'] == [SOURCE]
