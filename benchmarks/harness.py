"""Provider-only fixtures; production routes, graph and node functions stay intact.

Run from the repository root. No model download, database access or network is
allowed in offline mode. Data here is SYNTHETIC, never financial ground truth.
"""
import asyncio
import importlib
import socket
import sys
import threading
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
if (ROOT / 'benchmarks' / '.deps').exists():
    sys.path.insert(0, str(ROOT / 'benchmarks' / '.deps'))
SOURCE = 'https://example.com/synthetic-financial-fixture'
REPORT = '\n\n'.join(f'## {i}. {heading}\n- {body}' for i, (heading, body) in enumerate([
    ('Executive Summary', 'Synthetic company research fixture.'),
    ('Financial Metrics', 'Synthetic market capitalization: 1000000 USD.'),
    ('Competitive Position', 'Fixture only; no real investment conclusion.'),
    ('Key Risks', 'Real-world risks have not been evaluated.'),
    ('Opportunities & Outlook', 'Data not available.'), ('Sources', SOURCE)], 1))

def deny_network(*args, **kwargs):
    raise AssertionError('Offline benchmark attempted network access')

@contextmanager
def offline(delay=0.0):
    with ExitStack() as stack:
        # Windows asyncio creates a loopback socket pair internally. Permit only
        # that call stack, while continuing to reject application connections.
        local = threading.local()
        original_connect, original_pair = socket.socket.connect, socket.socketpair
        def guarded_connect(sock, address):
            if getattr(local, 'inside_pair', False):
                return original_connect(sock, address)
            return deny_network(sock, address)
        def internal_pair(*args, **kwargs):
            local.inside_pair = True
            try:
                return original_pair(*args, **kwargs)
            finally:
                local.inside_pair = False
        stack.enter_context(patch.object(socket, 'socketpair', internal_pair))
        stack.enter_context(patch.object(socket.socket, 'connect', guarded_connect))
        stack.enter_context(patch.object(socket.socket, 'connect_ex', deny_network))
        config = importlib.import_module('app.core.config')
        for key in ['google_api_key'] + [f'google_api_key_{i}' for i in range(2, 7)] + ['tavily_api_key']:
            stack.enter_context(patch.object(config.settings, key, 'offline-placeholder'))
        llm = importlib.import_module('app.agents.shared.llm')
        search = importlib.import_module('app.tools.search.tavily_search')
        retriever = importlib.import_module('app.tools.rag.retriever')
        market = importlib.import_module('app.tools.finance.market_data')
        # No persistent collection or embedding model is opened.
        store = Mock()
        store.as_retriever.return_value.invoke.return_value = []
        stack.enter_context(patch.object(retriever, 'get_vectorstore', return_value=store))
        stack.enter_context(patch.object(market.yf, 'Ticker', return_value=SimpleNamespace(info={
            'symbol': 'SYNTH', 'shortName': 'Synthetic Company', 'marketCap': 1000000,
            'trailingPE': 20, 'profitMargins': .1, 'currency': 'USD'})))
        calls = []
        async def structured(messages, schema):
            calls.append('planner')
            await asyncio.sleep(delay)
            return schema(is_finance_query=True, sector='Technology', ticker='AAPL',
                          search_queries=['fixture one', 'fixture two', 'fixture three', 'fixture four'])
        async def invoke(messages):
            is_report = len(messages) == 2
            calls.append('reporter' if is_report else 'analyst')
            await asyncio.sleep(delay)
            return SimpleNamespace(content=REPORT if is_report else 'Synthetic market capitalization: 1000000 USD.')
        async def web_search(query, max_results=3):
            await asyncio.sleep(delay)
            return [search.SearchResult(title='Synthetic fixture', content='Synthetic data only.', url=SOURCE)]
        stack.enter_context(patch.object(llm.gemini_client, 'ainvoke_structured', side_effect=structured))
        stack.enter_context(patch.object(llm.gemini_client, 'ainvoke', side_effect=invoke))
        stack.enter_context(patch.object(search.tavily_search_tool, 'search', side_effect=web_search))
        main = importlib.import_module('app.main')
        yield SimpleNamespace(app=main.app, llm=llm, search=search, retriever=retriever,
                              market=market, store=store, calls=calls)
