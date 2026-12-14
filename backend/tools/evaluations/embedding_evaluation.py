"""Post-hoc scoring of provisional pair labels; never used by runtime generation."""
from backend.domains.brand.semantic_dedup import THRESHOLD
def summarize(reviews):
    counts=dict(TP=0,FP=0,FN=0,TN=0)
    for row in reviews:
        positive=row['relation']=='same_meaning'
        predicted=row['cosine']>=THRESHOLD
        counts[('TP' if positive else 'FP') if predicted else ('FN' if positive else 'TN')]+=1
    return dict(**counts, precision=counts['TP']/(counts['TP']+counts['FP']) if counts['TP']+counts['FP'] else None,
                recall=counts['TP']/(counts['TP']+counts['FN']) if counts['TP']+counts['FN'] else None,
                undefined_denominator='null', label_status='provisional_human_ai_authored_needs_independent_review',
                disagreements=[r for r in reviews if r['mismatch']])
