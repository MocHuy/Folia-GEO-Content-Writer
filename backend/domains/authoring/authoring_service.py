from ...shared.crypto_utils import clean


class AuthoringDomainError(Exception):
    def __init__(self, message: str, code: str = "authoring_error"):
        super().__init__(message)
        self.message = message
        self.code = code


def count_article_words(content_sections: list[dict]) -> int:
    total = 0
    for s in content_sections:
        for p in s.get("paragraphs", []):
            total += len(clean(p).split())
        for item in s.get("list", []):
            total += len(clean(item).split())
        for row in s.get("table", []):
            for cell in row:
                total += len(clean(cell).split())
    return total
