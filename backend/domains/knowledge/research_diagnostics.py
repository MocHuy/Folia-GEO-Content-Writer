"""Bounded, public decision metadata. No model reasoning, prompts or provider bodies."""
import math


def source_diagnostics(source_id, raw_pools, ranked_pools, result, questions):
    selected = {c['id'] for c in result.get('chunks', [])}
    judgments = {c['chunkId']: c for c in result.get('relevanceTrace', [])}
    rows = []
    for index, pool in enumerate(raw_pools):
        ranked = {c['id']: c for c in ranked_pools[index]['chunks']}
        for chunk in pool['chunks']:
            if chunk['sourceId'] != source_id:
                continue
            final = ranked.get(chunk['id'], chunk)
            judgment = judgments.get(chunk['id'])
            scores = {key: value for key, value in final.get('scores', {}).items()
                      if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)}
            rows.append({'chunkId': chunk['id'], 'question': questions[index],
                         'retrievalScore': chunk.get('score'), 'scores': scores,
                         'passedCredibility': chunk['id'] in ranked,
                         'relevanceAssessed': judgment is not None,
                         'relevant': judgment.get('accepted') if judgment else None,
                         'questionIndexes': judgment.get('questionIndexes', []) if judgment else [],
                         'selected': chunk['id'] in selected})
    return {'candidateChunks': len(rows), 'chunks': rows[:32],
            'coverage': result.get('coverage'), 'missingQuestions': result.get('missingQuestions', [])}
