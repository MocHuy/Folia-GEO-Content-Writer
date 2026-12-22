"""Ultra-low-token shared-context banter generator for the 7 Folia mascots."""

import json
import threading
import time
from typing import Any

from backend.contracts.llm_contracts import validate

AGENT_IDS = ("research", "curator", "outline", "writer", "check", "editor", "supervisor")
TARGET_IDS = ("user",) + AGENT_IDS
POSES = ("talk", "jump", "wave", "blush", "cheer", "peek")
ACTIONS = ("none", "open_ready", "open_issue", "open_active", "open_notifications", "use_topic")

BANTER_SCHEMA = {
    "type": "object",
    "required": ["skits"],
    "additionalProperties": False,
    "properties": {
        "skits": {
            "type": "array",
            "minItems": 1,
            "maxItems": 5,
            "items": {
                "type": "object",
                "required": ["lines"],
                "additionalProperties": False,
                "properties": {
                    "lines": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 3,
                        "items": {
                            "type": "object",
                            "required": ["speaker", "target", "pose", "text", "action"],
                            "additionalProperties": False,
                            "properties": {
                                "speaker": {"type": "string", "enum": list(AGENT_IDS)},
                                "target": {"type": "string", "enum": list(TARGET_IDS)},
                                "pose": {"type": "string", "enum": list(POSES)},
                                "text": {"type": "string", "minLength": 4, "maxLength": 140},
                                "action": {"type": "string", "enum": list(ACTIONS)},
                            },
                        },
                    },
                },
            },
        },
    },
}

SYSTEM_PROMPT = (
    "Bạn viết lời thoại ngắn dễ thương bằng tiếng Việt cho 7 linh vật tòa soạn Folia dùng chung một ngữ cảnh:\n"
    "- research: Bé Tiêu (tìm nguồn, lanh lợi)\n"
    "- curator: Bé Bắp (lọc nguồn, cẩn thận)\n"
    "- outline: Bé Mè (lập dàn ý, sáng tạo, thích nhảy nhót)\n"
    "- writer: Bé Gạo (viết bản thảo, dịu dàng)\n"
    "- check: Bé Đậu (kiểm chứng, kỹ tính, dễ ngại)\n"
    "- editor: Bé Cám (biên tập, tinh tế)\n"
    "- supervisor: Bé Lứt (giám sát, ấm áp)\n"
    "Tạo đúng 4 mẩu thoại ngắn (mỗi mẩu 2-3 câu, mỗi câu tối đa 95 ký tự, tự nhiên, không dùng dấu gạch ngang dài):\n"
    "1) Một mẩu chào người dùng theo tên/buổi và nhắc gọn việc thật trong tòa soạn nếu có (bài sẵn sàng duyệt -> action='open_ready', bài cần xử lý -> action='open_issue', bài đang soạn -> action='open_active', hoặc gợi ý chủ đề -> action='use_topic').\n"
    "2) Một mẩu hai bé trêu nhau hoặc khoe nhảy (pose='jump' và 'cheer').\n"
    "3) Một mẩu truyền lời dễ thương giữa 2-3 bé (ví dụ nhờ bé A nhắn bé B dễ thương, bé B ngại với pose='blush').\n"
    "4) Một mẩu tương tác gần gũi với người dùng (khen chủ đề bài đang có, nhắc xem thông báo nếu có -> action='open_notifications', hoặc rủ viết bài mới).\n"
    "Chỉ nhắc đúng tên bài/chủ đề có trong dữ liệu đầu vào, không bịa số liệu hay bài không tồn tại."
)

_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_LAST_FORCE: dict[str, float] = {}
_CACHE_TTL_SECONDS = 900.0
_FORCE_COOLDOWN_SECONDS = 15.0


def _short(value: Any, limit: int = 72) -> str:
    text = " ".join(str(value or "").split()).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _sanitize_context(raw: dict[str, Any], user: dict[str, Any] | None, state: dict[str, Any]) -> dict[str, Any]:
    brand_name = _short((state.get("brand") or {}).get("name") or raw.get("brandName") or "tòa soạn", 48)
    display_name = _short(
        raw.get("displayName")
        or (user or {}).get("displayName")
        or (user or {}).get("username")
        or "bạn",
        32,
    )
    time_of_day = str(raw.get("timeOfDay") or "hôm nay").strip()[:20]
    ctx: dict[str, Any] = {
        "user": display_name,
        "brand": brand_name,
        "timeOfDay": time_of_day,
    }
    if raw.get("readyTitle"):
        ctx["readyArticle"] = _short(raw["readyTitle"], 64)
    if raw.get("activeTitle"):
        ctx["activeArticle"] = _short(raw["activeTitle"], 64)
    if raw.get("issueTitle"):
        ctx["issueArticle"] = _short(raw["issueTitle"], 64)
    if isinstance(raw.get("issueCount"), int) and raw["issueCount"] > 0:
        ctx["notificationCount"] = min(99, raw["issueCount"])
    if raw.get("sampleTopic"):
        ctx["suggestedTopic"] = _short(raw["sampleTopic"], 64)
    if raw.get("draftingTopic"):
        ctx["userTyping"] = _short(raw["draftingTopic"], 64)
    return ctx


def _clean_skits(raw_skits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned = []
    for skit in raw_skits:
        lines = []
        for line in skit.get("lines") or []:
            text = " ".join(str(line.get("text") or "").replace("—", ",").replace("–", ",").split()).strip()
            if len(text) < 4:
                continue
            speaker = line.get("speaker")
            target = line.get("target")
            pose = line.get("pose")
            action = line.get("action")
            if speaker not in AGENT_IDS:
                continue
            if target not in TARGET_IDS or target == speaker:
                target = "user"
            if pose not in POSES:
                pose = "talk"
            if action not in ACTIONS:
                action = "none"
            lines.append({
                "speaker": speaker,
                "target": target,
                "pose": pose,
                "text": text[:140],
                "action": action,
            })
        if lines:
            cleaned.append({"lines": lines})
    return cleaned


def generate_mascot_banter(
    *,
    ai_client: Any,
    store: Any,
    body: dict[str, Any],
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a tiny shared batch of mascot skits using at most one compact LLM call."""
    with store.lock:
        state_snapshot = {"brand": {"name": (store.state.get("brand") or {}).get("name", "")}}
        room_id = getattr(store, "newsroom_id", "default")

    ctx = _sanitize_context(body or {}, user, state_snapshot)
    force = bool((body or {}).get("force"))
    actor = (user or {}).get("username") or "anon"
    cache_key = f"{room_id}:{actor}:{json.dumps(ctx, ensure_ascii=False, sort_keys=True)}"
    now_ts = time.monotonic()

    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached and not force and (now_ts - cached[0]) < _CACHE_TTL_SECONDS:
            return {"source": "ai-cache", "skits": cached[1]}
        if force and (now_ts - _LAST_FORCE.get(actor, 0.0)) < _FORCE_COOLDOWN_SECONDS and cached:
            return {"source": "ai-cache", "skits": cached[1]}
        if force:
            _LAST_FORCE[actor] = now_ts

    if not ai_client:
        return {"source": "unavailable", "skits": []}

    try:
        response = ai_client.json(
            system=SYSTEM_PROMPT,
            user=json.dumps(ctx, ensure_ascii=False),
            schema=BANTER_SCHEMA,
            name="mascot_banter",
            maxTokens=520,
            temperature=0.85,
        )
        validated = validate(BANTER_SCHEMA, response.get("data"), "mascot_banter")
        skits = _clean_skits(validated.get("skits") or [])
    except Exception:
        return {"source": "fallback", "skits": []}

    if skits:
        with _CACHE_LOCK:
            if len(_CACHE) > 200:
                _CACHE.clear()
            _CACHE[cache_key] = (time.monotonic(), skits)
    return {"source": "ai", "skits": skits}
