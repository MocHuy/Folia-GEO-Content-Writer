from typing import Protocol, ContextManager, Any, Dict, List, Optional


class WorkspaceStoreProtocol(Protocol):
    state: Dict[str, Any]
    generation: int

    def connect(self) -> ContextManager[Any]:
        ...

    def save(self) -> None:
        ...

    def atomic_change(self) -> ContextManager[Any]:
        ...


class BrandRepositoryProtocol(Protocol):
    def brand_versions(self, profile_id: Optional[str] = None) -> List[Dict[str, Any]]:
        ...

    def brand_profile(self, profile_id: str, version: int) -> Dict[str, Any]:
        ...

    def save_brand_profile(self, document: dict, expected_version: int, actor: str, origin: str, **kwargs) -> Dict[str, Any]:
        ...


class PublicationRepositoryProtocol(Protocol):
    def job(self, job_id: str) -> Dict[str, Any]:
        ...

    def jobs(self, kind: str, article_id: str) -> List[Dict[str, Any]]:
        ...

    def revisions(self, article_id: str) -> List[Dict[str, Any]]:
        ...

    def revision(self, revision_id: str) -> Dict[str, Any]:
        ...


class SourceRepositoryProtocol(Protocol):
    def log_fetch_attempt(self, domain: str, outcome: str, data: dict, fetch_call_id: Optional[str] = None) -> None:
        ...

    def sync_source_snapshot(self, db: Any, source: dict) -> None:
        ...
