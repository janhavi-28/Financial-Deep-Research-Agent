import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from benchmarks.harness import REPORT

@pytest.mark.parametrize('report', [None, '', 'Failed to generate final report.', REPORT.replace('- Data not available.', '')])
def test_incomplete_report_returns_gateway_error(client, monkeypatch, report):
    from app.api.routes import research
    monkeypatch.setattr(research.research_graph, 'ainvoke', AsyncMock(return_value={'final_report':report}))
    response = client.post('/api/v1/research/', json={'query':'Research Apple'})
    assert response.status_code == 502
    assert response.json()['status'] == 'error'

def test_provider_credentials_not_in_response_or_logs(client, env, caplog):
    secret = 'synthetic-secret-credential'
    env.llm.gemini_client.ainvoke_structured.side_effect = RuntimeError('401 api_key=' + secret)
    response = client.post('/api/v1/research/', json={'query':'Research Apple'})
    assert response.status_code == 502
    assert secret not in response.text and secret not in caplog.text

@pytest.mark.parametrize('value,expected', [(0,0),(-.1,-10),(None,None)])
def test_margin_values_remain_distinct(env, monkeypatch, value, expected):
    from app.tools.finance import ratios
    monkeypatch.setattr(ratios.yf, 'Ticker', lambda _: SimpleNamespace(info={'profitMargins':value}))
    assert ratios.extract_key_ratios('SYNTH')['Profit_Margin'] == expected

@pytest.mark.parametrize('record', [{'marketCap':'bad'},{'marketCap':True},{'marketCap':float('nan')},{'error':'bad','marketCap':100}])
def test_invalid_metrics_are_rejected(env, monkeypatch, record):
    from app.agents.nodes import finance
    monkeypatch.setattr(finance,'get_company_info',lambda _: record)
    result=asyncio.run(finance.finance_node({'company_symbol':'AAPL'}))
    assert 'error' in result['financial_data']

@pytest.mark.parametrize('ticker', ['MSFT','INFY.NS','RELIANCE.BO','VOD.L','BRK-B'])
def test_ticker_exchange_preserved(env, ticker):
    from app.agents.nodes.finance import finance_node
    result=asyncio.run(finance_node({'company_symbol':ticker,'query':'Compare Indian competitors','sector_classification':'IT'}))
    assert result['ticker']==ticker

def test_retriever_creation_failure_has_no_citations(env):
    env.store.as_retriever.side_effect=RuntimeError('fixture')
    assert env.retriever.retrieve_financial_context('query') == ('No local RAG context available.', [])
