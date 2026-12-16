from ...agent.article_text import blocks, words


def compare_similarity(article, sources, related=()):
    entries = [(path, text, words(text)) for path, text in blocks(article)]
    tokens = [word for _, _, values in entries for word in values]
    positions = [(path, i) for path, _, values in entries for i in range(len(values))]
    grams = [tuple(tokens[i:i + 8]) for i in range(max(0, len(tokens) - 7))]
    bank = [('source', s['id'], s.get('content') or '\n'.join(c['quote'] for c in s.get('chunks', []))) for s in sources]
    bank += [('article', a['id'], ' '.join(text for _, text in blocks(a))) for a in related if a['id'] != article.get('id')]
    results = []
    matches = []
    for kind, ref, text in bank:
        source_words = words(text)
        source_grams = {}
        for i in range(max(0, len(source_words) - 7)):
            source_grams.setdefault(tuple(source_words[i:i + 8]), i)
        hit = [i for i, gram in enumerate(grams) if gram in source_grams]
        ratio = len(hit) / len(grams) if grams else 0
        results.append({'kind': kind, 'id': ref, 'matched': len(hit), 'total': len(grams),
                        'ratio': ratio, 'passed': ratio <= .05})
        spans = []
        for i in hit:
            if spans and i <= spans[-1][1]:
                spans[-1][1] = i + 8
            else:
                spans.append([i, i + 8])
        for start, end in spans:
            source_start = source_grams[grams[start]]
            matches.append({'kind': kind, 'id': ref, 'location': positions[start][0],
                            'endLocation': positions[end - 1][0], 'startToken': positions[start][1],
                            'endToken': positions[end - 1][1] + 1, 'text': ' '.join(tokens[start:end]),
                            'sourceStartToken': source_start})
    ratio = max((r['ratio'] for r in results), default=0)
    return {'method': '8-gram-occurrences', 'threshold': .05, 'ratio': ratio,
            'passed': bool(grams) and bool(bank) and ratio <= .05,
            'complete': bool(grams) and bool(bank), 'comparisons': results, 'matches': matches}


def similarity_findings(similarity, source_ids):
    if similarity['passed']:
        return []
    if not similarity['complete']:
        return [('article', 'Chưa đủ nội dung hoặc nguồn để so sánh 8-gram.')]
    failures = sorted((c for c in similarity['comparisons'] if not c['passed']),
                      key=lambda c: c['ratio'], reverse=True)
    findings = []
    threshold = similarity['threshold']
    for row in failures:
        matches = (m for m in similarity['matches'] if (m['kind'], m['id']) == (row['kind'], row['id']))
        match = max(matches, key=lambda m: len(m['text'].split()), default=None)
        kind, ref = row['kind'], row['id']
        target = (f'nguồn [{source_ids.index(ref) + 1}]' if kind == 'source' and ref in source_ids
                  else ('nguồn ' if kind == 'source' else 'bài ') + ref)
        findings.append((match['location'] if match else 'article',
                         f"Tỷ lệ 8-gram trùng với {target}: {row['ratio']:.2%}, giới hạn {threshold:.0%}."))
    return findings
