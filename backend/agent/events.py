"""Public activity summaries for the editorial workflow."""
from uuid import uuid4

from .content import now


def log(a, node, message, kind='info', **details):
    run = {'activityId': a['activityId']} if a.get('activityId') else {}
    a.setdefault('trace', []).append({
        'id': str(uuid4()), 'at': now(), 'node': node, 'message': message, 'kind': kind,
        **run, **details,
    })


def begin_activity(article, message):
    article['activityId'] = str(uuid4())
    log(article, 'start', message)
