"""Public activity summaries for the editorial workflow."""
from uuid import uuid4
import threading

from .content import now

_sinks = {}
_sink_lock = threading.RLock()


def bind_journal(article, room, journal):
    key = (article['id'], article.get('activityId'))
    run = journal.summary(article, room)
    with _sink_lock:
        _sinks[key] = (journal, run)
    return key


def unbind_journal(key):
    with _sink_lock:
        _sinks.pop(key, None)


def log(a, node, message, kind='info', **details):
    run = {'activityId': a['activityId']} if a.get('activityId') else {}
    event = {
        'id': str(uuid4()), 'at': now(), 'node': node, 'message': message, 'kind': kind,
        **run, **details,
    }
    a.setdefault('trace', []).append(event)
    with _sink_lock:
        sink = _sinks.get((a.get('id'), a.get('activityId')))
    if sink:
        sink[0].event(sink[1], {**event, 'contentVersion': a.get('contentVersion'), 'contentHash': a.get('contentHash')})


def begin_activity(article, message):
    article['activityId'] = str(uuid4())
    log(article, 'start', message)
