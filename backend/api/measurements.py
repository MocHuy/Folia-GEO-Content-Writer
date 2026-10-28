"""Legacy deterministic keyword experiment, explicitly not AI visibility."""

from uuid import uuid4

from ..agent.content import approval_current, now
from ..agent.retrieval import normalize


def measure_keywords(state):
    prompts = [
        "cách pha trà thảo mộc",
        "chọn trà thảo mộc",
        "bảo quản trà thảo mộc",
        "dụng cụ pha trà",
        "trà hoa cúc",
        "quà tặng trà",
        "trà tại nhà",
        "trà pha tại nhà",
    ]
    published = [
        article
        for article in state["articles"]
        if article["status"] == "published" and approval_current(article)
    ]
    rows = []
    for index, prompt in enumerate(prompts):
        words = normalize(prompt).split()
        matches = [
            article
            for article in published
            if sum(word in normalize(article["keyword"]).split() for word in words)
            / len(words)
            >= 0.7
        ]
        rows.append({
            "id": f"p{index + 1}",
            "prompt": prompt,
            "before": 0,
            "after": 3 if matches else 0,
            "citations": [matches[0]["id"]] if matches else [],
        })
    after = sum(row["after"] for row in rows)
    measurement = {
        "id": str(uuid4()),
        "at": now(),
        "mode": "retrieval-simulation",
        "total": 24,
        "repeats": 3,
        "before": 0,
        "after": after,
        "rate": int(after / 24 * 100 + 0.5),
        "rows": rows,
        "publishedCount": len(published),
    }
    state["measurements"].insert(0, measurement)
    return measurement
