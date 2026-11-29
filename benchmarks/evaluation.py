"""Conservative deterministic checks. Provenance is NOT factual correctness."""
import re
from urllib.parse import urlparse

SECTIONS = ['Executive Summary', 'Financial Metrics', 'Competitive Position',
            'Key Risks', 'Opportunities & Outlook', 'Sources']

def inspect_report(report, allowed_sources=()):
    report = report if isinstance(report, str) else ''
    bodies = []
    for i, heading in enumerate(SECTIONS, 1):
        match = re.search(rf'^## {i}\. {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)',
                          report, re.M | re.S)
        bodies.append(bool(match and match.group(1).strip()))
    urls = sorted(set(re.findall(r'https?://[^\s<>\)\]]+', report)))
    valid = [u for u in urls if urlparse(u).netloc and urlparse(u).scheme in ('http', 'https')]
    return {'complete': all(bodies) and len(report.split()) < 800,
            'section_coverage': sum(bodies) / 6,
            'citation_count': len(urls),
            'citation_syntax_fraction': len(valid) / len(urls) if urls else None,
            'citation_provenance_fraction': sum(u in allowed_sources for u in urls) / len(urls) if urls else None,
            'unsupported_urls': [u for u in urls if u not in allowed_sources],
            'factual_accuracy': None, 'claim_support': None}

def completed(payload):
    return (isinstance(payload, dict) and payload.get('status') == 'success'
            and inspect_report(payload.get('final_report'))['complete'])

def compare_metric(observation, reference):
    """Require metric, period, currency and unit alignment before comparing values."""
    if any(observation.get(k) != reference.get(k) for k in ('metric', 'period', 'currency', 'unit')):
        return None
    return abs(observation['value'] - reference['value']) <= reference.get('absolute_tolerance', 0)

def retrieval_scores(retrieved_ids, relevant_ids, k):
    chosen = list(dict.fromkeys(retrieved_ids))[:k]
    relevant = set(relevant_ids)
    hits = sum(x in relevant for x in chosen)
    return {'precision_at_k': hits / k, 'recall_at_k': hits / len(relevant) if relevant else None}
