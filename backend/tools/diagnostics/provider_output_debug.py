"""CLI-only, opt-in local capture of schema-invalid JSON or malformed content."""
import json
import re
from backend.tools.diagnostics.provider_http_debug import HttpErrorRecorder
from uuid import uuid4


class InvalidOutputRecorder(HttpErrorRecorder):
    """Reuse key/header redaction, never accept a request or response envelope.

    Captured business data is still private; review/redact before sharing.
    """
    def __init__(self, key, *, root=None):
        super().__init__(key, root=root)
        self.directory = self.root / '.local' / 'prompt-output-debug'

    def __call__(self, data):
        # Compatibility for validation without a provider attempt context.
        self._save(self._redact(data))

    def record_schema(self, data, *, attempt):
        self._save(dict(attempt=attempt, reason='invalid_output', output=self._redact(data)),
                   attempt=attempt, reason='invalid_output')

    def record_invalid_json(self, text, *, attempt, parse_position):
        # Invalid JSON cannot safely be traversed to redact nested header/key fields.
        # Omit all text if it resembles an embedded request/header/credential object.
        if re.search(r'(?i)["\']?(?:headers?|request|authorization|api[_-]?key|secret|token)["\']?\s*[:=]', text):
            text = '[OMITTED_POSSIBLE_CREDENTIALS_OR_HEADERS]'
        self._save(dict(attempt=attempt, reason='invalid_json',
                        parse_position=parse_position, content=self._text(text)),
                   attempt=attempt, reason='invalid_json')

    def _save(self, value, *, attempt=None, reason='invalid_output'):
        try:
            local = (self.root / '.local').resolve()
            directory = self.directory.resolve()
            if local != self.root / '.local' or not directory.is_relative_to(local):
                raise ValueError('unsafe_debug_directory')
            encoded = json.dumps(value, ensure_ascii=False, indent=2)
            if len(encoded.encode('utf-8')) > 1_048_576:
                self.status = 'omitted_too_large'
                return
            directory.mkdir(parents=True, exist_ok=True)
            prefix = reason + (f'-attempt-{attempt}' if attempt is not None else '')
            path = directory / (prefix + '-' + uuid4().hex + '.json')
            with path.open('x', encoding='utf-8') as stream:
                stream.write(encoded + '\n')
            self.files.append(path.relative_to(self.root).as_posix())
            self.status = 'saved'
        except Exception:
            self.status = 'write_failed'
