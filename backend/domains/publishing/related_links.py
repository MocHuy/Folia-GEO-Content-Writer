"""Related reading from exact first-party evidence URLs in this newsroom."""
from urllib.parse import urlsplit

from backend.agent.article_text import has_phrase
from backend.domains.knowledge.domain_policy import brand_domains
from backend.integrations.wordpress.renderer import safe_url


def link_candidates(article, brand):
    hosts = set(brand_domains(brand))
    refs = {(ref.get('sourceId'), ref.get('chunkId')) for ref in article.get('citations', [])}
    topic = ' '.join(filter(None, (article.get('title'), article.get('keyword'),
                                   *article.get('secondaryKeywords', []))))
    items = []
    seen = set()
    for source in article.get('evidenceSources', []):
        url = safe_url(source.get('originalUrl'), https_only=True)
        title = source.get('title', '').strip()
        if not url or not title or url in seen:
            continue
        parsed = urlsplit(url)
        if parsed.hostname not in hosts or parsed.path in ('', '/'):
            continue  # No homepage, invented path or global CTA.
        if not (has_phrase(topic, title) or any(
                (source['id'], chunk['id']) in refs and not (chunk.get('security') or {}).get('suspicious')
                for chunk in source.get('chunks', []))):
            continue
        items.append({'id': source['id'], 'title': title, 'url': url})
        seen.add(url)
    return items[:12]
