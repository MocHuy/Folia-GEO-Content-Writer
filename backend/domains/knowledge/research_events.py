"""Public operational research events; never model reasoning or raw prompts."""
from backend.agent.content import now
import json
import logging

logger = logging.getLogger('uvicorn.error')


def emit(callback, phase, status, message, **details):
    event = {'phase': phase, 'status': status, 'message': message, 'at': now(), **details}
    # Docker captures the configured server stderr. Exclude page bodies and quotations.
    diagnostic = {key: value for key, value in event.items()
                  if key not in {'sourceCredibility', 'candidates'}}
    if event.get('sourceCredibility'):
        report = event['sourceCredibility']
        diagnostic['sourceCredibility'] = {key: report[key] for key in
            ('sourceId', 'url', 'status', 'score', 'threshold', 'knownWeight', 'errorCode', 'attempts', 'cacheHit')
            if key in report}
        diagnostic['sourceCredibility']['criteria'] = {
            key: {'rating': criterion['rating'], 'reason': criterion['reason']}
            for key, criterion in report.get('criteria', {}).items()}
    logger.info('research_diagnostic %s', json.dumps(diagnostic, ensure_ascii=False, default=str))
    if callback:
        callback(event)
    return event
