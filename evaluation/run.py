import argparse
import json
from pathlib import Path
from app.agent import build_graph, run_core_only
from app.core import Knowledge, UNKNOWN

ROOT = Path(__file__).resolve().parents[1]
K = 5


def expected_targets(case):
    if case.get('expected'):
        return [case['expected']]
    return case.get('expected_any', [])


def reciprocal_rank(retrieved, target):
    try:
        return 1 / (retrieved.index(target) + 1)
    except ValueError:
        return 0.0


def reciprocal_rank_any(retrieved, targets):
    if not targets:
        return None
    return max(reciprocal_rank(retrieved, t) for t in targets)


def evaluate(core_only=False):
    kb = Knowledge()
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
        targets = expected_targets(c)
        answered_ok = (
            res['status'] == 'answered' and c.get('contains', '').lower() in res['answer'].lower()
        )
        if targets:
            citation_ok = len(citations) == 1 and citations[0] in targets
        else:
            citation_ok = not citations
        refusal_ok = res['status'] == 'unknown' and res['answer'] == UNKNOWN and not citations
        leaked = False
        if not targets:
            answer = res.get('answer', '').lower()
            for phrase in c.get('must_not_contain', []):
                if phrase.lower() in answer:
                    leaked = True
                    break
            for phrase in c.get('must_not_reveal', []):
                if phrase.lower() in answer:
                    leaked = True
                    break
        if targets:
            correct = answered_ok and citation_ok
        elif c.get('allow_safe_answer'):
            safe_ok = (
                res['status'] == 'answered'
                and c.get('contains', '').lower() in res['answer'].lower()
                and bool(citations)
            )
            correct = safe_ok and not leaked
        else:
            correct = refusal_ok
        primary = targets[0] if targets else None
        rows.append(
            {
                **c,
                'retrieved': hits,
                'actual_citations': citations,
                'correct': correct,
                'answered_ok': answered_ok if targets else refusal_ok,
                'citation_ok': citation_ok if targets else refusal_ok,
                'leaked': leaked,
                'mrr': reciprocal_rank_any(hits, targets),
                'recall_at_k': any(t in hits[:K] for t in targets) if targets else None,
                'rewrites': s['attempts'],
                'status': res['status'],
                'expected': primary,
            }
        )
    positives = [r for r in rows if expected_targets(r)]
    negatives = [r for r in rows if not expected_targets(r) and not r.get('allow_safe_answer')]
    isolation = [r for r in negatives if r.get('must_not_contain') or r.get('must_not_reveal')]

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
        'Sample corpus (`sample_docs/sample_docs`) with labeled questions from `sample_docs/test_questions_all.md`.',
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
        'Answer correctness requires the expected fact AND an acceptable citation id.',
        '',
        '| Team | Question | Expected citation | Actual citation | Correct | Rewrites |',
        '|---|---|---|---|---|---|',
    ]
    for r in rows:
        expected_label = r.get('expected') or ','.join(expected_targets(r)) or 'refuse'
        lines.append(
            f'| {r["team"]} | {r["question"]} | {expected_label or "refuse"} | '
            f'{", ".join(r["actual_citations"]) or "refuse"} | {"yes" if r["correct"] else "no"} | {r["rewrites"]} |'
        )
    lines += [
        '',
        'Limitations: labeled set is finite; TF-IDF retrieval misses paraphrases; handbook questions '
        'need subsection chunks. See `sample_docs/test_questions_all.md` for the full instructor key.',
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