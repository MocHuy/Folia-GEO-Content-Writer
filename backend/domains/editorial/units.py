import re
from ...shared.crypto_utils import clean, digest


RECIPE_AMOUNT_HEADERS = {
    "lượng dùng gợi ý", "lượng gợi ý", "định lượng gợi ý", "lượng tham khảo",
    "lượng dùng đề xuất", "lượng đề xuất", "định lượng đề xuất",
}
RECIPE_AMOUNT = re.compile(
    r"\d+(?:[.,/]\d+)?(?:\s*[-–]\s*\d+(?:[.,/]\d+)?)?\s*"
    r"(?:ml|l|g|kg|thìa(?:\s+(?:cà phê|canh))?|muỗng(?:\s+(?:cà phê|canh))?)",
    re.I,
)


def recipe_amount(headers, column, text):
    """Only a bare amount under an explicitly suggested ingredient-quantity column."""
    names = [clean(value).casefold() for value in headers]
    return (column < len(names) and names[column] in RECIPE_AMOUNT_HEADERS
            and "nguyên liệu" in names and bool(RECIPE_AMOUNT.fullmatch(clean(text))))


def units(a):
    result = []

    def add(path, text, category, context=None, *, suggested_amount=False):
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
                    **({"suggestedRecipeAmount": True} if suggested_amount else {}),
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
                add(f"content.{i}.table.{r}.{c}", text, "table", ctx,
                    suggested_amount=r > 0 and recipe_amount(table[0], c, text))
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
