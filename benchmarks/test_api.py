from unittest.mock import AsyncMock
import pytest
from benchmarks.evaluation import completed

def test_health_and_real_report_route(client):
    assert client.get('/health/').json()['status'] == 'ok'
    response = client.post('/api/v1/research/', json={'query': 'Research Apple financial performance'})
    assert response.status_code == 200
    assert response.headers['content-type'] == 'application/json'
    assert completed(response.json())

@pytest.mark.parametrize('query', ['', '  ', 'abcd'])
def test_empty_short_queries(client, env, query):
    assert client.post('/api/v1/research/', json={'query': query}).json()['status'] == 'error'
    assert env.calls == []

@pytest.mark.parametrize('body', [{}, {'query': None}, {'query': 12}, {'query': []}])
def test_schema_validation(client, body):
    assert client.post('/api/v1/research/', json=body).status_code == 422

def test_trimming_truncation_and_ticker(client, monkeypatch):
    from app.api.routes import research
    invoke = AsyncMock(return_value={'final_report': 'fixture'})
    monkeypatch.setattr(research.research_graph, 'ainvoke', invoke)
    client.post('/api/v1/research/', json={'query': '  ' + 'x'*600, 'company_symbol': 'INFY.NS'})
    state = invoke.call_args.args[0]
    assert state['query'] == 'x'*500
    assert state['company_symbol'] == 'INFY.NS'

def test_uncaught_graph_failure(client, monkeypatch):
    from app.api.routes import research
    monkeypatch.setattr(research.research_graph, 'ainvoke', AsyncMock(side_effect=TimeoutError('fixture timeout')))
    assert client.post('/api/v1/research/', json={'query': 'Research Apple'}).json()['status'] == 'error'

@pytest.mark.xfail(raises=AssertionError, reason='API declares success even when graph contains no report')
def test_missing_report_not_success(client, monkeypatch):
    from app.api.routes import research
    monkeypatch.setattr(research.research_graph, 'ainvoke', AsyncMock(return_value={}))
    assert client.post('/api/v1/research/', json={'query': 'Research Apple'}).json()['status'] == 'error'

def test_upload_rejects_non_pdf(client):
    assert client.post('/api/v1/documents/upload', data={'ticker':'AAPL'},
                       files={'file': ('fixture.txt', b'fixture')}).status_code == 400
