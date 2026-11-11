import json
from fastapi import Request
from ..errors import ApiError


async def parse_body(request: Request, max_size: int = 65536) -> dict:
    if hasattr(request.state, "body"):
        return request.state.body
    parts = []
    size = 0
    async for part in request.stream():
        size += len(part)
        if size > max_size:
            raise ApiError(413, "Nội dung yêu cầu quá lớn.")
        parts.append(part)
    try:
        body = json.loads(b"".join(parts) or b"{}")
    except (ValueError, UnicodeError):
        raise ApiError(400, "Dữ liệu JSON không hợp lệ.") from None
    if not isinstance(body, dict):
        raise ApiError(400, "Đầu vào phải là JSON object.")
    request.state.body = body
    return body
