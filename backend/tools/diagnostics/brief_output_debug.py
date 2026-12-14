"""B02 CLI-only reuse of the opt-in local invalid-output recorder."""
from backend.tools.diagnostics.provider_output_debug import InvalidOutputRecorder
from uuid import uuid4


class BriefOutputRecorder(InvalidOutputRecorder):
    def __init__(self, key, *, root=None):
        super().__init__(key, root=root)
        self.directory = self.root / '.local' / 'brief-output-debug'
        self.run_id = uuid4().hex

    def _save(self, value, **kwargs):
        payload = dict(value) if isinstance(value, dict) else dict(output=value)
        super()._save(dict(payload, run_id=self.run_id), **kwargs)

    def record_metadata(self, metadata):
        # Separate local sidecar, no source text/user/system/request/headers.
        self._save(dict(metadata=self._redact(metadata), phase=metadata['phase'],
                        attempt=metadata['attempt'], reason='extraction_metadata'),
                   attempt=metadata['attempt'], reason='extraction_metadata')

    def record_candidate(self, data, *, attempt, issues):
        reason = 'invalid_output' if issues and all(i['code'].startswith('schema_') for i in issues) else 'invalid_contract'
        self._save(dict(attempt=attempt, reason=reason, issues=issues,
                        output=self._redact(data)), attempt=attempt, reason=reason)
