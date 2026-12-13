"""Exact-host JSON policy. Environment variables never supply policy entries."""
import copy
import json
from pathlib import Path
from urllib.parse import urlsplit

from .research_fetch import domain_list
from .source_retrieval import normalize

ALLOWLIST_PATH = Path(__file__).resolve().parents[3] / 'config' / 'allowlist.json'
TOPICS = {
    'health': ('suc khoe', 'benh', 'y te', 'health', 'medical'),
    'nutrition': ('dinh duong', 'nutrition', 'caffeine', 'duong huyet'),
    'coffee': ('ca phe', 'coffee', 'caffeine'),
    'tea': ('tra', 'tea', 'thao moc', 'herbal'),
    'culture': ('tam linh', 'van hoa', 'tin nguong', 'spiritual', 'culture'),
    'technology': ('cong nghe', 'tri tue nhan tao', 'technology', 'artificial intelligence'),
    'consumer': ('tieu dung', 'nguoi mua', 'mua hang', 'chon mua', 'quyet dinh mua', 'gen z', 'gioi tre', 'consumer', 'purchase'),
    'business': ('kinh te', 'kinh doanh', 'thi truong', 'gia ca', 'doanh nghiep', 'business', 'economy', 'market'),
    'trade': ('thuong mai', 'xuat khau', 'nhap khau', 'trade', 'export', 'import'),
    'agriculture': ('nong nghiep', 'nong san', 'agriculture', 'farming'),
    'statistics': ('thong ke', 'so lieu', 'khao sat', 'statistics', 'survey'),
    'policy': ('chinh sach', 'quy dinh', 'nghi dinh', 'policy', 'regulation'),
    'education': ('giao duc', 'hoc sinh', 'sinh vien', 'education', 'student'),
}


def validate_entries(entries):
    if not isinstance(entries, list) or len(entries) > 200:
        raise ValueError('Policy cần danh sách tối đa 200 domain.')
    result, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - {'domain', 'tier', 'topics'}:
            raise ValueError('Mỗi nguồn chỉ gồm domain, tier, topics.')
        domain = domain_list([entry.get('domain', '')])[0]
        tier = entry.get('tier', 'C')
        topics = entry.get('topics', ['general'])
        if tier not in ('A', 'B', 'C'):
            raise ValueError('Tier chỉ nhận A, B, C.')
        if (not isinstance(topics, list) or not 1 <= len(topics) <= 20
                or any(not isinstance(t, str) or not t.strip() or len(t) > 80 for t in topics)):
            raise ValueError('Topics cần 1-20 nhãn, mỗi nhãn tối đa 80 ký tự.')
        if domain in seen:
            raise ValueError('Domain bị lặp.')
        seen.add(domain)
        result.append({'domain': domain, 'tier': tier, 'topics': list(dict.fromkeys(t.strip().lower() for t in topics))})
    return result


def load_policy(path=ALLOWLIST_PATH):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if data.get('version') != 1:
        raise ValueError('Phiên bản allowlist không hỗ trợ.')
    return validate_entries(data['domains'])


def brand_domains(brand):
    """Only hosts explicitly supplied by the newsroom, including activated profiles."""
    values = [brand.get('website', ''), *brand.get('websiteDomains', [])]
    hosts = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        host = urlsplit(value if '://' in value else 'https://' + value).hostname
        if host:
            hosts.extend(domain_list([host]))
    return list(dict.fromkeys(hosts))


def domain_tier(domain, brand):
    """Approved exact brand hosts are first-party Tier A; approval stays separate."""
    if (domain.get('policyStatus') == 'allowlist' and not domain.get('archivedAt')
            and domain.get('domain') in brand_domains(brand)):
        return 'A'
    return domain.get('trustTier')


def effective_policy(base, store=None):
    if store is not None:
        return [{'domain': d['domain'], 'tier': domain_tier(d, store.state.get('brand', {})), 'topics': d.get('categories') or ['khác']}
                for d in store.state.get('sourceDomains', []) if d['policyStatus'] == 'allowlist' and not d.get('archivedAt')]
    return copy.deepcopy(base)


def domain_groups(topic, entries):
    """Prioritize related specialists, then expand to relevant and general sources."""
    text = ' ' + normalize(topic).lower() + ' '
    matched = {tag for tag, terms in TOPICS.items() if any(' ' + term + ' ' in text for term in terms)}
    def related(entry):
        topics = [normalize(t).lower().replace('_', ' ') for t in entry['topics']]
        return (any(' ' + t + ' ' in text for t in topics if t != 'general')
                or any(tag in topics or any(term in topics for term in TOPICS[tag]) for tag in matched))
    general = [e for e in entries if 'general' in e['topics']]
    preferred = [e for e in entries if related(e)] or general or entries
    order = {'A': 0, 'B': 1, 'C': 2}
    primary = sorted([e for e in preferred if e['tier'] in ('A', 'B')], key=lambda e: order[e['tier']])
    primary = primary or preferred
    # Keep general publishers available without routing a consumer question
    # into unrelated medical or other specialist domains.
    rest = sorted([e for e in entries if e not in primary and (e in preferred or e in general)],
                  key=lambda e: order.get(e['tier'], 3))
    return [e['domain'] for e in primary], [e['domain'] for e in rest]
