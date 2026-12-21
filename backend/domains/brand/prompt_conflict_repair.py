"""When the web B04 may settle a stopped set by itself.

The rewrite loop that lived here ran only in the UC01 evaluation. Since 18/12/2026 the evaluation runs
B04 as the web does for a fresh set (replace_repeats), so only this check is left.
"""


def auto_drop_ready(result):
    """Only a completed pair review whose open pairs are all same_answer qualifies."""
    report=result.get('report') or {}
    if result.get('status')!='needs_review' or not result.get('candidate_prompts'):
        return []
    if not any(i.get('code')=='semantic_pairs_need_review' for i in report.get('issues',[])):
        return []
    if not report.get('pair_reviews') or report['pair_reviews'][-1].get('status')!='reviewed':
        return []
    decisions=(report.get('final_pairs') or {}).get('semantic_decisions',[])
    if any(p.get('verdict')=='uncertain' for p in decisions):
        return []
    return [p for p in decisions if p.get('verdict')=='same_answer']
