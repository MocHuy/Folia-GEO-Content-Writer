from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from backend.agent.content import digest
from backend.api.errors import ApiError
from backend.domains.knowledge.source_management import SourceManagement


def setup_service(content='A guide to food and healthy eating.'):
    member = dict(id='m', snapshotId='snap', selectedSource=dict(
        id='s', snapshotId='snap', title='Food guide', originalUrl='https://example.org/food', content=content))
    article = dict(id='a', status='draft', articleSources=[member])
    store = SimpleNamespace(state=dict(articles=[article], sources=[]), lock=nullcontext(), atomic_change=nullcontext)
    calls = []
    def generate(**kwargs):
        calls.append(kwargs)
        return {'data': {'categories': ['ẩm_thực', 'sức_khỏe']}}
    service = SourceManagement(store, client=SimpleNamespace(json=generate))
    # Exercise persistence through the member mutation separately from content invalidation.
    saved = []
    service.mutate_member = lambda body, user: saved.append(body)
    return service, member, calls, saved


def test_ai_reads_saved_url_and_applies_multiple_allowed_labels():
    service, member, calls, saved = setup_service()
    result = service.source_categories(dict(articleId='a', membershipId='m', token=digest(member)), {'role': 'owner'})
    assert result['categories'] == ['ẩm_thực', 'sức_khỏe']
    assert 'A guide to food' in calls[0]['user']
    assert 'https://example.org/food' in calls[0]['user']
    assert saved[0]['categories'] == result['categories']


@pytest.mark.parametrize('content,token', [('', None), ('Saved article', 'stale')])
def test_missing_content_or_stale_source_never_calls_ai(content, token):
    service, member, calls, saved = setup_service(content)
    with pytest.raises(ApiError):
        service.source_categories(dict(articleId='a', membershipId='m', token=token or digest(member)), {'role': 'owner'})
    assert not calls and not saved
