"""Apply manual edits to a B01 candidate without reanalyzing its sources."""
import copy
import re
from urllib.parse import urlsplit
from uuid import uuid4

from .brand_brief import LABELS, fact_leaves
from .brand_service import BrandDomainError, REQUIRED_BRAND_FIELDS

LIMITS = {**{field: high for field, (_, high) in REQUIRED_BRAND_FIELDS.items()}, 'tagline': 160}
STRING_LISTS = ('aliases', 'products', 'forbidden', 'website_domains', 'claims')
EDITABLE = {*LIMITS, *STRING_LISTS, 'personas', 'competitors'}
# Where typed values came from: the version editor or answers to the clarification questions.
REFERENCES = {'edit': 'user:edit', 'clarification': 'user:clarification'}
HOST = re.compile(r'(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}')


def _text(value, label, low, high):
    if not isinstance(value, str) or not low <= len(value.strip()) <= high:
        raise BrandDomainError(f'{label} cần từ {low} đến {high} ký tự.')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise BrandDomainError(f'{label} chứa ký tự Unicode không hợp lệ.') from None
    return value.strip()


def _personas(rows, previous):
    if not isinstance(rows, list) or len(rows) > 20:
        raise BrandDomainError('Tối đa 20 chân dung khách hàng.')
    allowed = {row['id'] for row in previous}
    seen = set()
    result = []
    for row in rows:
        if not isinstance(row, dict) or set(row) not in ({'name', 'need'}, {'id', 'name', 'need'}):
            raise BrandDomainError('Mỗi chân dung cần tên hoặc nhãn và nhu cầu.')
        if 'id' in row:
            identifier = row['id']
            if not isinstance(identifier, str) or identifier not in allowed or identifier in seen:
                raise BrandDomainError('Mã chân dung không hợp lệ hoặc bị trùng.')
            seen.add(identifier)
        else:
            identifier = 'persona-' + uuid4().hex
        result.append(dict(id=identifier, name=_text(row['name'], 'Tên hoặc nhãn chân dung', 1, 200),
                           need=_text(row['need'], 'Nhu cầu', 1, 2000)))
    return result


def _competitors(rows, previous):
    """Declared competitors; B03 navigational rows outside the brand budget target them."""
    if not isinstance(rows, list) or len(rows) > 20:
        raise BrandDomainError('Tối đa 20 đối thủ.')
    allowed = {row['id'] for row in previous}
    seen, names, result = set(), set(), []
    for row in rows:
        if not isinstance(row, dict) or set(row) not in ({'name', 'aliases'}, {'id', 'name', 'aliases'}):
            raise BrandDomainError('Mỗi đối thủ cần tên và danh sách bí danh.')
        if 'id' in row:
            identifier = row['id']
            if not isinstance(identifier, str) or identifier not in allowed or identifier in seen:
                raise BrandDomainError('Mã đối thủ không hợp lệ hoặc bị trùng.')
            seen.add(identifier)
        else:
            identifier = 'competitor-' + uuid4().hex
        name = _text(row['name'], 'Tên đối thủ', 1, 200)
        if not isinstance(row['aliases'], list) or len(row['aliases']) > 10:
            raise BrandDomainError('Mỗi đối thủ có tối đa 10 bí danh.')
        aliases = [_text(alias, 'Bí danh đối thủ', 1, 200) for alias in row['aliases']]
        if name.casefold() in names or len({a.casefold() for a in aliases} | {name.casefold()}) != len(aliases) + 1:
            raise BrandDomainError('Tên và bí danh đối thủ không được trùng.')
        names.add(name.casefold())
        result.append(dict(id=identifier, name=name, aliases=aliases))
    return result


def _host(term):
    host = urlsplit(term if '//' in term else '//' + term).hostname or ''
    if not HOST.fullmatch(host):
        raise BrandDomainError('Tên miền không hợp lệ, ví dụ: thuonghieu.vn.')
    return host


def _string_list(field, value, previous):
    label = LABELS[field].capitalize()
    if not isinstance(value, list) or len(value) > 20:
        raise BrandDomainError(f'{label} phải là danh sách tối đa 20 mục.')
    terms = [_text(term, label, 1, 500) for term in value]
    if field == 'forbidden' and len('\n'.join(terms)) > 500:
        raise BrandDomainError('Danh sách từ cấm tối đa 500 ký tự.')
    if field == 'website_domains':
        terms = [_host(term) for term in terms]
    if len({term.casefold() for term in terms}) != len(terms):
        raise BrandDomainError(f'{label} không được trùng.')
    if field != 'claims':
        return terms
    # Typed claims stay unverified; a kept claim keeps its existing status and evidence.
    known = {row['text']: row for row in previous}
    return [copy.deepcopy(known[term]) if term in known else dict(text=term, status='unverified', evidence_refs=[])
            for term in terms]


def edit_profile(previous, changes, source='edit'):
    if not isinstance(changes, dict) or not changes or set(changes) - EDITABLE:
        raise BrandDomainError('Cần ít nhất một trường hồ sơ có thể chỉnh sửa.')
    if source not in REFERENCES:
        raise BrandDomainError('Nguồn chỉnh sửa không hợp lệ.')
    document = copy.deepcopy(previous)
    attrs = document['attributes']
    changed = {}
    for field, value in changes.items():
        if field in LIMITS:
            required_min = REQUIRED_BRAND_FIELDS.get(field, (0, 0))[0]
            low = required_min if field == 'name' or isinstance(value, str) and value.strip() else 0
            value = _text(value, LABELS[field].capitalize(), low, LIMITS[field]) or None
        elif field in STRING_LISTS:
            value = _string_list(field, value, attrs[field])
        elif field == 'competitors':
            value = _competitors(value, attrs[field])
        else:
            value = _personas(value, attrs[field])
        if value != attrs[field]:
            changed[field] = value
    if not changed:
        raise BrandDomainError('Hồ sơ không có thay đổi.')

    # Reuse original citations when a list item moves or only part of a persona changes.
    retained = {}
    for field, value in changed.items():
        root = f'/attributes/{field}'
        if field == 'personas':
            old_index = {row['id']: index for index, row in enumerate(attrs[field])}
            for index, row in enumerate(value):
                before = old_index.get(row['id'])
                if before is None:
                    continue
                for key in ('name', 'need'):
                    if row[key] == attrs[field][before][key]:
                        retained[f'{root}/{before}/{key}'] = f'{root}/{index}/{key}'
        elif field == 'competitors':
            old_index = {row['id']: index for index, row in enumerate(attrs[field])}
            for index, row in enumerate(value):
                before = old_index.get(row['id'])
                if before is not None and row['name'] == attrs[field][before]['name']:
                    retained[f'{root}/{before}/name'] = f'{root}/{index}/name'
        elif field == 'claims':
            old_index = {row['text']: index for index, row in enumerate(attrs[field])}
            for index, row in enumerate(value):
                if row['text'] in old_index:
                    retained[f'{root}/{old_index[row["text"]]}/text'] = f'{root}/{index}/text'
        elif field in STRING_LISTS:
            old_index = {term: index for index, term in enumerate(attrs[field])}
            for index, term in enumerate(value):
                if term in old_index:
                    retained[f'{root}/{old_index[term]}'] = f'{root}/{index}'

    document['version'] += 1
    attrs.update(changed)
    document['provenance'] = [dict(p, path=retained.get(p['path'], p['path'])) for p in document['provenance']
                              if p['path'].split('/')[2] not in changed or p['path'] in retained]
    document['missing_info'] = [field for field in document['missing_info'] if field not in changed]
    document['confirmed_absent'] = [field for field in document['confirmed_absent'] if field not in changed]
    document['clarification_questions'] = [q for q in document['clarification_questions'] if q['field'] not in changed]

    source_id = ('manual-edit-' if source == 'edit' else 'clarification-') + uuid4().hex
    parts, offset = [], 0
    covered = {p['path'] for p in document['provenance']}
    for field, value in changed.items():
        if not value:
            document['missing_info'].append(field)
            document['clarification_questions'].append(dict(field=field, question=f'Bạn có thể bổ sung {LABELS[field]} không?'))
            continue
        for path, quote in fact_leaves(value, '/attributes/' + field):
            if path in covered:
                continue
            prefix = LABELS[field] + ': '
            start = offset + len(prefix)
            end = start + len(quote)
            parts.append(prefix + quote + '\n')
            document['provenance'].append(dict(path=path, source_id=source_id, quote=quote, start=start, end=end))
            offset = end + 1
    if parts:
        document['sources'].append(dict(id=source_id, kind='clarification', reference=REFERENCES[source], text=''.join(parts)))
    return document
