"""Response-only local debug recorder, instantiated only by opt-in trial CLIs.

Never receives request/headers. This is a minimized, redacted copy, not an exact
wire capture. Files remain sensitive and require manual review before sharing.
"""

from backend.paths import ROOT
import json
from pathlib import Path
import re
from uuid import uuid4

MAX_DEBUG_BYTES = 65_536
OMIT_KEYS = frozenset({'request', 'requestbody', 'requestheaders', 'headers', 'authorization',
    'apikey', 'key', 'secret', 'token', 'accesstoken', 'refreshtoken', 'cookie', 'setcookie',
    'messages', 'prompt', 'input', 'brief'})


class HttpErrorRecorder:
    def __init__(self, key, *, root=None):
        self.root = (Path(root) if root is not None else ROOT).resolve()
        self.directory = self.root / '.local' / 'prompt-http-debug'
        self.key = key
        self.files = []
        self.status = 'not_triggered'

    def summary(self):
        return {'enabled': True, 'status': self.status, 'files': self.files.copy()}

    def _text(self, text):
        if self.key:
            text = text.replace(self.key, '[REDACTED_KEY]')
        if re.search(r"(?i)(?:authorization|headers?|request(?:[_ -]?body)?|curl)[\"']?\s*[:=]", text):
            return '[OMITTED_POSSIBLE_REQUEST_OR_HEADERS]'
        return re.sub(r'(?i)Bearer\s+\S+', 'Bearer [REDACTED]', text)

    def _redact(self, value):
        if isinstance(value, dict):
            return {self._text(k): self._redact(v) for k, v in value.items()
                    if re.sub(r'[^a-z]', '', k.casefold()) not in OMIT_KEYS}
        if isinstance(value, list):
            return [self._redact(v) for v in value]
        return self._text(value) if isinstance(value, str) else value

    def __call__(self, status, body):
        try:
            # Resolve before mkdir/open to reject symlinks/junctions escaping .local.
            local = (self.root / '.local').resolve()
            directory = self.directory.resolve()
            if local != self.root / '.local' or not directory.is_relative_to(local):
                raise ValueError('unsafe_debug_directory')
            if len(body) > MAX_DEBUG_BYTES:
                # Never write a truncated JSON prefix which might split a sensitive field/key.
                value = {'http_status': status, 'body_format': 'omitted_too_large', 'response': None}
            else:
                text = body.decode('utf-8', errors='replace')
                try:
                    response = self._redact(json.loads(text))
                    body_format = 'json_redacted'
                except (ValueError, RecursionError):
                    response = self._text(text)
                    body_format = 'text_redacted'
                value = {'http_status': status, 'body_format': body_format, 'response': response}
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / ('http-error-' + uuid4().hex + '.json')
            with path.open('x', encoding='utf-8') as stream:
                json.dump(value, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
            self.files.append(path.relative_to(self.root).as_posix())
            self.status = 'saved'
        except Exception:
            self.status = 'write_failed'  # Never expose local paths or raw exceptions.
