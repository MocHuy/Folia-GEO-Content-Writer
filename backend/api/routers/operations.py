"""Operational journal across newsrooms, gated by the admin middleware."""
from datetime import date

from fastapi import APIRouter, Query, Request

from ..errors import ApiError

router = APIRouter(prefix='/api/admin/operations', tags=['admin'])


@router.get('')
def runs(request: Request, room: str = '', problem: bool = False, offset: int = Query(0, ge=0, le=10000),
         agent: str = '', since: str = '', until: str = '', q: str = Query('', max_length=120),
         account: str = ''):
    try:
        for value in (since, until):
            if value:
                date.fromisoformat(value)
        if since and until and since > until:
            raise ValueError()
    except ValueError:
        raise ApiError(400, 'Khoảng ngày lọc không hợp lệ.') from None
    journal = request.app.state.operations
    rooms = {entry['id']: entry for entry in request.app.state.newsroom_services.newsrooms.list_with_owners()}
    recorded_rooms = journal.rooms()
    for room_id in recorded_rooms:
        rooms.setdefault(room_id, dict(id=room_id, name='Hệ thống' if room_id == 'system' else room_id, owner=None))
    scope = [room_id for room_id in recorded_rooms if not account or rooms[room_id]['owner'] == account]
    result = journal.runs(scope, room=room, problem=problem, offset=offset,
                          agent=agent, since=since, until=until, q=q)
    result['rooms'] = list(rooms.values())
    return result


@router.get('/runs/{run_id}')
def detail(run_id: str, request: Request, agent: str = '', level: str = ''):
    journal = request.app.state.operations
    result = journal.detail(run_id, journal.rooms(), agent=agent, level=level)
    if result is None:
        raise ApiError(404, 'Không tìm thấy lượt chạy.')
    return result
