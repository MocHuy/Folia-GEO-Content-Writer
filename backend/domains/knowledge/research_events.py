"""Public operational research events; never model reasoning or raw prompts."""
from backend.agent.content import now


def emit(callback, phase, status, message, **details):
    event = {'phase': phase, 'status': status, 'message': message, 'at': now(), **details}
    if callback:
        callback(event)
    return event
