from .workspace import Store
from .postgres_schema import PostgresWorkspaceAdapter
from .interfaces.workspace import WorkspaceStoreProtocol


def get_workspace_store(path_or_url: str = ".local/workspace.sqlite3") -> WorkspaceStoreProtocol:
    target = str(path_or_url).strip()
    if target.startswith("postgresql://") or target.startswith("postgres://"):
        return PostgresWorkspaceAdapter(target)
    return Store(path_or_url)
