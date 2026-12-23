from ...shared.crypto_utils import content_hash, digest, evidence_hash
from ..editorial.approval_gate import reasons
from ..editorial.readability import opening_findings
from backend.domains.publishing.contracts import GROUPS, editor_gate_errors
from backend.domains.publishing.schema import validate as validate_schema_jsonld


class PublishingDomainError(Exception):
    def __init__(self, message: str, code: str = "publishing_error"):
        super().__init__(message)
        self.message = message
        self.code = code


def calculate_report_binding(article: dict, brand: dict) -> str:
    return digest({
        "content": content_hash(article),
        "brand": digest(brand, sort_keys=True),
        "evidence": evidence_hash(article),
        "verification": article.get("verification"),
        "editorReview": article.get("editorReview"),
        "schemaResult": article.get("schemaResult"),
    }, sort_keys=True)


def content_binding(article: dict, brand: dict) -> str:
    """Content approval survives markup generation, never a change to its inputs."""
    return digest({"content": content_hash(article), "brand": digest(brand, sort_keys=True),
                   "evidence": evidence_hash(article), "verification": article.get("verification"),
                   "editorReview": article.get("editorReview")}, sort_keys=True)


def evaluate_content_gate(article: dict, brand: dict, revision_id: str, *, editor_revision_id: str | None = None) -> list[str]:
    errors = reasons(article)
    if not article.get("aiDisclosure"):
        errors.append("Thiếu nhãn AI.")
    if not article.get("content"):
        errors.append("Bài chưa có nội dung.")
    errors += article.get("validationIssues", [])
    errors += editor_gate_errors(article.get("editorReview") or {}, article, editor_revision_id or revision_id,
                                 allow_fixture=article.get("engine") != "ai", brand=brand)
    return list(dict.fromkeys(errors))


def content_warnings(article: dict) -> list[str]:
    """Advisory publication warnings; do not change the editorial score or gate."""
    review = article.get("editorReview") or {}
    warnings = [message for _, message in opening_findings(article)]
    warnings.extend(
        f"{item['message']} {item['suggestion']}".strip()
        for item in review.get("items", [])
        if not item["passed"] and GROUPS[item["group"]] in {"seo", "geo", "brand"}
    )
    return list(dict.fromkeys(warnings))


def evaluate_publication_gate(article: dict, brand: dict, revision_id: str, allow_fixture: bool = False,
                              *, editor_revision_id: str | None = None) -> list[str]:
    errors = reasons(article)
    if not article.get("aiDisclosure"):
        errors.append("Thiếu nhãn AI.")
    if not article.get("content"):
        errors.append("Bài chưa có nội dung.")
    if article.get("engine") != "ai" and not allow_fixture:
        errors.append("Xuất bản dữ liệu demo bị tắt; không dùng fixture làm bài AI thật.")
    errors += article.get("validationIssues", [])
    review = article.get("editorReview") or {}
    editor_errors = editor_gate_errors(review, article, editor_revision_id or revision_id, allow_fixture, brand=brand)
    if editor_errors:
        errors.append("Thiếu EditorReview đạt, hiện hành (score ≥80, compliance=true, đúng revision/hash).")
        errors.extend(editor_errors)
    schema = article.get("schemaResult") or {}
    if (
        not schema.get("valid")
        or schema.get("revisionId") != revision_id
        or schema.get("contentHash") != content_hash(article)
        or schema.get("brandHash") != digest(brand, sort_keys=True)
        or validate_schema_jsonld(schema.get("jsonld"), article, brand)
    ):
        errors.append("Thiếu JSON-LD hợp lệ cho phiên bản/brand hiện tại.")
    return list(dict.fromkeys(errors))
