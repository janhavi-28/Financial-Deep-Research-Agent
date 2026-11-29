"""Score saved observations without provider calls or an LLM judge.

Input JSON is a list of objects with id, company, ticker, report,
observed_metrics (metric/period/unit/currency/value), and optional annotated
retrieved_ids/relevant_ids. Captured source URLs establish provenance only.
No live citation fetching is performed; factual claim support needs review.
"""
import argparse
import json
from pathlib import Path
from benchmarks.evaluation import inspect_report, compare_metric, retrieval_scores

def evaluate(dataset, observations):
    cases = {c['id']:c for c in dataset['questions']}
    references = {r['id']:r for r in dataset['financial_references']}
    rows = []
    seen = set()
    for observation in observations:
        case = cases[observation['id']]
        if case['id'] in seen:
            raise ValueError('Duplicate observation id')
        seen.add(case['id'])
        comparisons = []
        for metric in observation.get('observed_metrics', []):
            eligible = [compare_metric(metric,references[r]) for r in case['financial_reference_ids']]
            comparable = [v for v in eligible if v is not None]
            comparisons.append(comparable[0] if comparable else None)
        row = {'id':case['id'],
               'company_correct':observation.get('company','').casefold() == case['company'].casefold(),
               'ticker_correct':observation.get('ticker') == case['expected_ticker'],
               'numeric_comparisons':comparisons,
               'quality':inspect_report(observation.get('report'), observation.get('captured_source_urls',[])),
               'source_relevance':None, 'citation_reachability':None,
               'unsupported_claim_rate':None, 'retrieval':None}
        if 'retrieved_ids' in observation and observation.get('relevant_ids'):
            row['retrieval'] = retrieval_scores(observation['retrieved_ids'],observation['relevant_ids'],observation.get('k',5))
        rows.append(row)
    comparable = [v for row in rows for v in row['numeric_comparisons'] if v is not None]
    return {'method':'deterministic; no LLM judge; no external URL checks',
            'evaluated_questions':len(rows), 'dataset_questions':len(cases),
            'ticker_accuracy':sum(r['ticker_correct'] for r in rows)/len(rows) if rows else None,
            'company_accuracy':sum(r['company_correct'] for r in rows)/len(rows) if rows else None,
            'comparable_numeric_observations':len(comparable),
            'numeric_accuracy':sum(comparable)/len(comparable) if comparable else None,
            'rows':rows}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('observations',type=Path)
    parser.add_argument('--dataset',type=Path,default=Path(__file__).with_name('evaluation_dataset.json'))
    parser.add_argument('--output',type=Path,default=Path(__file__).with_name('quality_results.json'))
    args = parser.parse_args()
    args.output.write_text(json.dumps(evaluate(json.loads(args.dataset.read_text()),
                                              json.loads(args.observations.read_text())),indent=2),encoding='utf-8')
