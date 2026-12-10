"""Account-wide journal; access is checked again on each list/detail request."""
from fastapi import APIRouter, Request, Query
from datetime import date
from ..errors import ApiError

router = APIRouter(prefix='/api/operations', tags=['operations'])


def permitted_rooms(request):
    user = request.state.user
    rooms = request.app.state.newsroom_services.newsrooms.list_for(user['username'])
    return {r['id']: r['name'] for r in rooms}


@router.get('')
def runs(request: Request, room: str = '', problem: bool = False, offset: int = Query(0, ge=0, le=10000),
         agent: str = '', since: str = '', until: str = '', q: str = Query('', max_length=120)):
    rooms = permitted_rooms(request)
    if room and room not in rooms:
        raise ApiError(403, 'Bạn không có quyền xem nhật ký của tòa soạn này.')
    try:
        for value in (since, until):
            if value:
                date.fromisoformat(value)
        if since and until and since > until:
            raise ValueError()
    except ValueError:
        raise ApiError(400, 'Khoảng ngày lọc không hợp lệ.') from None
    result = request.app.state.operations.runs(list(rooms), room=room, problem=problem, offset=offset,
                                              agent=agent, since=since, until=until, q=q)
    result['rooms'] = [{'id': key, 'name': name} for key, name in rooms.items()]
    return result


@router.get('/runs/{run_id}')
def detail(run_id: str, request: Request, agent: str = '', level: str = ''):
    rooms = permitted_rooms(request)
    result = request.app.state.operations.detail(run_id, list(rooms), agent=agent, level=level)
    if result is None:
        raise ApiError(404, 'Không tìm thấy lượt chạy trong phạm vi được phép xem.')
    return result
