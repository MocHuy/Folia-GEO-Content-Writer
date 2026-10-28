"""Append-only event entries for a local article workflow."""
from uuid import uuid4
from .content import now

def log(a, node, message, kind='info'):
    a.setdefault('trace', []).append({'id': str(uuid4()), 'at': now(), 'node': node, 'message': message, 'kind': kind})
