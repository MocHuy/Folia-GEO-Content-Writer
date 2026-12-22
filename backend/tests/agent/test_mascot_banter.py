from types import SimpleNamespace
import threading

from backend.agent import mascot_banter


class _StubStore:
    newsroom_id = "room-test"

    def __init__(self):
        self.lock = threading.RLock()
        self.state = {"brand": {"name": "Hiên Trà"}}


class _StubClient:
    def __init__(self):
        self.calls = []

    def json(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "data": {
                "skits": [
                    {
                        "lines": [
                            {
                                "speaker": "outline",
                                "target": "writer",
                                "pose": "jump",
                                "text": "Bé Gạo ơi, nhìn mình nhảy nè!",
                                "action": "none",
                            },
                            {
                                "speaker": "writer",
                                "target": "outline",
                                "pose": "cheer",
                                "text": "Ối Bé Mè nhảy cao quá chừng luôn!",
                                "action": "none",
                            },
                        ]
                    }
                ]
            }
        }


def test_mascot_banter_uses_single_shared_call_and_caches():
    mascot_banter._CACHE.clear()
    mascot_banter._LAST_FORCE.clear()
    store = _StubStore()
    client = _StubClient()
    user = {"username": "huy", "displayName": "Huy"}
    body = {"displayName": "Huy", "timeOfDay": "buổi chiều", "readyTitle": "Cách pha trà hoa cúc"}

    first = mascot_banter.generate_mascot_banter(ai_client=client, store=store, body=body, user=user)
    second = mascot_banter.generate_mascot_banter(ai_client=client, store=store, body=body, user=user)

    assert first["source"] == "ai"
    assert second["source"] == "ai-cache"
    assert len(client.calls) == 1
    assert client.calls[0]["maxTokens"] == 520
    assert first["skits"][0]["lines"][0]["speaker"] == "outline"


def test_mascot_banter_graceful_when_ai_unavailable():
    mascot_banter._CACHE.clear()
    store = _StubStore()
    result = mascot_banter.generate_mascot_banter(ai_client=None, store=store, body={}, user={"username": "u"})
    assert result == {"source": "unavailable", "skits": []}
