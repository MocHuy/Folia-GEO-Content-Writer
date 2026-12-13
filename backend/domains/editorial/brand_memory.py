"""Room-scoped editorial decisions used as constraints in future runs."""

import copy
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from ...api.errors import ApiError, text
from ...shared.crypto_utils import now

RETENTION_DAYS = 180
MAX_NOTES = 20
CONTACT_DETAIL = re.compile(r'@|https?://|(?:\+?\d[ .()-]*){8,}', re.I)


def active_notes(state):
    cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
    return [note for note in state.get('brandMemory', [])
            if datetime.fromisoformat(note['updatedAt'].replace('Z', '+00:00')) > cutoff]


def purge_expired_notes(store):
    with store.lock:
        notes = active_notes(store.state)
        if len(notes) != len(store.state.get('brandMemory', [])):
            with store.atomic_change():
                store.state['brandMemory'] = notes


def update_note(store, note_id, value=None, *, delete=False):
    if not delete:
        value = text(value, 'Ghi nhớ biên tập', 3, 400)
        if CONTACT_DETAIL.search(value):
            raise ApiError(400, 'Chỉ lưu quy tắc biên tập. Bỏ email, số điện thoại và liên kết cá nhân.')
    with store.atomic_change():
        notes = active_notes(store.state)
        if note_id:
            note = next((row for row in notes if row['id'] == note_id), None)
            if note is None:
                raise ApiError(404, 'Không tìm thấy ghi nhớ biên tập.')
            if delete:
                notes.remove(note)
            else:
                note.update(text=value, updatedAt=now())
        else:
            if len(notes) >= MAX_NOTES:
                raise ApiError(409, 'Tòa soạn đã có 20 ghi nhớ. Xóa hoặc cập nhật một mục trước.')
            note = {'id': uuid4().hex, 'text': value, 'createdAt': now(), 'updatedAt': now()}
            notes.append(note)
        store.state['brandMemory'] = notes
        return copy.deepcopy(note)
