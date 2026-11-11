import re
from ...shared.crypto_utils import clean, digest


def units(a):
    result = []

    def add(path, text, category, context=None):
        if clean(text):
            ctx = text if context is None else context
            result.append(
                {
                    "id": "u:" + digest({"path": path, "text": text, "context": ctx})[:24],
                    "path": path,
                    "text": text,
                    "context": ctx,
                    "category": category,
                    "numerical": bool(re.search(r"\d", clean(text))),
                }
            )

    def sentences(path, text, category):
        for i, part in enumerate(re.split(r"(?<=[.!?])\s+", text)):
            add(f"{path}.sentence.{i}", part, category, text)

    add("title", a["title"], "title")
    sentences("excerpt", a.get("excerpt", ""), "excerpt")
    for i, s in enumerate(a["content"]):
        add(f"content.{i}.heading", s["heading"], "heading")
        for field, cat in [("paragraphs", "paragraph"), ("list", "list")]:
            for j, text in enumerate(s.get(field, [])):
                sentences(f"content.{i}.{field}.{j}", text, cat)
        table = s.get("table", [])
        for r, row in enumerate(table):
            ctx = " | ".join(row) if r == 0 else "; ".join(
                (f"{(table[0][c] if c < len(table[0]) else c + 1)}: {v}" for c, v in enumerate(row))
            )
            for c, text in enumerate(row):
                add(f"content.{i}.table.{r}.{c}", text, "table", ctx)
    return result


def claim(unit, text=None):
    text = clean(text if text is not None else unit["text"])
    has_num = bool(re.search(r"\d", text))
    c_type = "numerical" if has_num else "qualitative"
    return {
        "id": "claim:" + digest({"unitId": unit["id"], "text": text})[:24],
        "unitId": unit["id"],
        "claimType": c_type,
        "text": text,
        "importance": "important",
        "verdict": "unverifiable",
        "action": "rewrite" if has_num else "keep",
        "checked": False,
        "sourceId": None,
        "quote": "",
        "evidenceIds": [],
        "evidence": [],
    }
