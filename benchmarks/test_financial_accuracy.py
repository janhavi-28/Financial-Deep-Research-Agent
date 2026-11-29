import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import pandas as pd
import pytest
from benchmarks.evaluation import compare_metric, retrieval_scores

def test_sma_known_arithmetic(env):
    from app.tools.finance.calculations import calculate_moving_averages
    assert calculate_moving_averages(pd.DataFrame({'Close':range(1,201)})) == {'SMA_50':175.5,'SMA_200':100.5}
    assert calculate_moving_averages(pd.DataFrame({'Close':[1]*49})) == {'SMA_50':0.,'SMA_200':0.}

@pytest.mark.parametrize('values,expected', [([120,100],20), ([-80,-100],20), ([100,0],None), ([100],None)])
def test_yoy_synthetic_edge_cases(env, values, expected):
    from app.tools.finance.calculations import calculate_yoy_growth
    assert calculate_yoy_growth(pd.DataFrame([values], index=['Total Revenue'])) == expected

def test_yoy_against_sourced_historical_reference(env):
    from app.tools.finance.calculations import calculate_yoy_growth
    refs = json.loads((Path(__file__).parent/'evaluation_dataset.json').read_text())['financial_references']
    assert calculate_yoy_growth(pd.DataFrame([[refs[0]['value'], refs[1]['value']]], index=['Total Revenue'])) == 2.02

def test_metric_units_and_period_are_required():
    r = dict(metric='revenue',period='FY2024',unit='million',currency='USD',value=100)
    assert compare_metric(r, r) is True
    assert compare_metric(dict(r, value=101), r) is False
    assert compare_metric(dict(r, unit='billion'), r) is None
    assert retrieval_scores(['a','b'], ['b','c'], 2) == {'precision_at_k':.5,'recall_at_k':.5}

def test_finance_explicit_ticker_priority(env, monkeypatch):
    from app.agents.nodes import finance
    calls = []
    def info(ticker):
        calls.append(ticker)
        return {'marketCap':100,'trailingPE':20}
    monkeypatch.setattr(finance,'get_company_info',info)
    result = asyncio.run(finance.finance_node({'company_symbol':'msft','extracted_ticker':'AAPL'}))
    assert calls == ['MSFT'] and result['financial_data']['trailingPE'] == 20

@pytest.mark.xfail(raises=AssertionError, reason='market_data adapter drops valuation and profitability fields consumed by finance node')
def test_market_adapter_retains_financial_metrics(env):
    from app.agents.nodes.finance import finance_node
    result = asyncio.run(finance_node({'company_symbol':'AAPL'}))
    assert result['financial_data']['trailingPE'] == 20

@pytest.mark.xfail(raises=AssertionError, reason='Zero profit margin is incorrectly converted to missing data')
def test_zero_margin_is_valid(env, monkeypatch):
    from app.tools.finance import ratios
    monkeypatch.setattr(ratios.yf,'Ticker',lambda _: SimpleNamespace(info={'profitMargins':0}))
    assert ratios.extract_key_ratios('SYNTH')['Profit_Margin'] == 0

def test_dataset_coverage():
    dataset = json.loads((Path(__file__).parent/'evaluation_dataset.json').read_text())
    cases = dataset['questions']
    assert len(cases) >= 20 and len({c['id'] for c in cases}) == len(cases)
    assert {c['market'] for c in cases} == {'India','US'}
    assert all(c['query'] and c['expected_ticker'] for c in cases)
