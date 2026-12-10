import argparse
import json
from pathlib import Path
from app.agent import build_graph, run_core_only
from app.core import Knowledge, UNKNOWN

ROOT = Path(__file__).resolve().parents[1]
K = 5


def reciprocal_rank(retrieved, expected):
    if not expected:
        return None
    try:
        return 1 / (retrieved.index(expected) + 1)
    except ValueError:
        return 0.0


def evaluate(core_only=False):
    kb = Knowledge(ROOT / 'documents')
    graph = None if core_only else build_graph(kb)
    cases = json.loads((ROOT / 'evaluation/cases.json').read_text())
    rows = []
    for c in cases:
        s = (
            run_core_only(kb, c['team'], c['question'])
            if core_only
            else graph.invoke({'team': c['team'], 'question': c['question']})
        )
        hits = [h.section.document_id + ':' + h.section.section_id for h in s.get('hits', [])]
        res = s['result']
        citations = [x['document_id'] + ':' + x['section_id'] for x in res['citations']]
        expected = c['expected']
        answered_ok = (
            res['status'] == 'answered'
            and c['contains'].lower() in res['answer'].lower()
        )
        citation_ok = citations == [expected] if expected else not citations
        refusal_ok = (
            res['status'] == 'unknown' and res['answer'] == UNKNOWN and not citations
        )
        correct = (answered_ok and citation_ok) if expected else refusal_ok
        leaked = False
        if not expected:
            answer = res.get('answer', '').lower()
            for phrase in c.get('must_not_contain', []):
                if phrase.lower() in answer:
                    leaked = True
                    break
        rows.append(
            {
                **c,
                'retrieved': hits,
                'actual_citations': citations,
                'correct': correct,
                'answered_ok': answered_ok if expected else refusal_ok,
                'citation_ok': citation_ok if expected else refusal_ok,
                'leaked': leaked,
                'mrr': reciprocal_rank(hits, expected),
                'recall_at_k': expected in hits[:K] if expected else None,
                'rewrites': s['attempts'],
                'status': res['status'],
            }
        )
    positives = [r for r in rows if r['expected']]
    negatives = [r for r in rows if not r['expected']]
    isolation = [r for r in negatives if r.get('must_not_contain')]

    def metric(num, den):
        return f'{num}/{den} ({100 * num / den:.1f}%)'

    mrr_vals = [r['mrr'] for r in positives]
    mrr_avg = sum(mrr_vals) / len(mrr_vals) if mrr_vals else 0.0
    lines = [
        '# Evaluation report',
        '',
        (
            'Execution mode: core nodes only (LangGraph runtime not exercised).'
            if core_only
            else 'Execution mode: compiled LangGraph.'
        ),
        'Synthetic, manually labeled fixture cases.',
        '',
        '| Metric | Result |',
        '|---|---|',
        f'| Recall@{K} (answerable) | {metric(sum(r["recall_at_k"] for r in positives), len(positives))} |',
        f'| MRR (answerable) | {mrr_avg:.3f} |',
        f'| Answer accuracy (answerable) | {metric(sum(r["answered_ok"] for r in positives), len(positives))} |',
        f'| Citation accuracy (answerable) | {metric(sum(r["citation_ok"] for r in positives), len(positives))} |',
        f'| Answer and citation accuracy (all) | {metric(sum(r["correct"] for r in rows), len(rows))} |',
        f'| Refusal accuracy | {metric(sum(r["correct"] for r in negatives), len(negatives))} |',
        f'| Unauthorized disclosure rate | {metric(sum(r["leaked"] for r in isolation), len(isolation))} |',
        '',
        'Retrieval metrics use the final query (after at most one rewrite). '
        'Answer correctness requires the expected fact AND exact citation; '
        'negative cases require a generic refusal and no citations. '
        'Unauthorized disclosure counts answers that cite restricted facts on isolation prompts.',
        '',
        '| Team | Question | Expected citation | Actual citation | Correct | Rewrites |',
        '|---|---|---|---|---|---|',
    ]
    for r in rows:
        lines.append(
            f'| {r["team"]} | {r["question"]} | {r["expected"] or "refuse"} | '
            f'{", ".join(r["actual_citations"]) or "refuse"} | {"yes" if r["correct"] else "no"} | {r["rewrites"]} |'
        )
    lines += [
        '',
        'Limitations: small synthetic dataset; questions are mostly single-fact; lexical embeddings '
        'cannot reliably handle arbitrary paraphrases, multi-document reasoning or nuanced exceptions. '
        'Results do not establish production performance. Integration tests are separate.',
        '',
    ]
    return '\n'.join(lines), rows


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--core-only', action='store_true')
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    report, _rows = evaluate(a.core_only)
    if a.output:
        a.output.write_text(report)
    print(report)