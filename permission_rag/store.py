"""SQLite chunk store. The permission filter runs inside the SQL query."""

import sqlite3
import threading
from typing import FrozenSet, Iterable, List

from .gate import Scope
from .models import Chunk
from .search import tokenize


class Store:
    """Holds chunks and their allowed roles. Never returns a chunk outside a scope."""

    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)  # API serves from a thread pool
        self._lock = threading.Lock()
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                id TEXT PRIMARY KEY, doc_id TEXT, source_type TEXT, title TEXT,
                text TEXT, account TEXT, effective TEXT, version INTEGER);
            CREATE TABLE IF NOT EXISTS chunk_roles (chunk_id TEXT, role TEXT);
            CREATE INDEX IF NOT EXISTS idx_roles ON chunk_roles(role, chunk_id);
            """
        )

    def add(self, chunks: Iterable[Chunk]) -> None:
        """Insert chunks (replacing any with the same id)."""
        with self._lock:
            for c in chunks:
                self.db.execute("DELETE FROM chunk_roles WHERE chunk_id = ?", (c.id,))
                self.db.execute(
                    "INSERT OR REPLACE INTO chunks VALUES (?,?,?,?,?,?,?,?)",
                    (c.id, c.doc_id, c.source_type, c.title, c.text, c.account, c.effective, c.version),
                )
                self.db.executemany(
                    "INSERT INTO chunk_roles VALUES (?,?)", [(c.id, r) for r in c.allowed_roles]
                )
            self.db.commit()

    def account_terms(self) -> FrozenSet[str]:
        """Searchable words from ALL account names (names only, no content)."""
        with self._lock:
            rows = self.db.execute("SELECT DISTINCT account FROM chunks WHERE account IS NOT NULL").fetchall()
        return frozenset(t for (a,) in rows for t in tokenize(a.replace("-", " ")))

    def count(self) -> int:
        """Number of stored chunks."""
        with self._lock:
            return self.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]

    def visible_to(self, scope: Scope) -> List[Chunk]:
        """Return only the chunks this scope may see. Filtering happens in SQL."""
        sql = (
            "SELECT c.id, c.doc_id, c.source_type, c.title, c.text, c.account, c.effective, c.version "
            "FROM chunks c JOIN chunk_roles r ON r.chunk_id = c.id AND r.role = ? "
        )
        params: List[object] = [scope.role]
        if not scope.all_accounts:
            marks = ",".join("?" for _ in scope.accounts)
            sql += f"WHERE c.account IS NULL OR c.account IN ({marks or 'NULL'})"
            params += list(scope.accounts)
        with self._lock:
            rows = self.db.execute(sql, params).fetchall()
            role_rows = self.db.execute("SELECT chunk_id, role FROM chunk_roles").fetchall()
        roles = {}
        for cid, role in role_rows:
            roles.setdefault(cid, []).append(role)
        return [
            Chunk(id=r[0], doc_id=r[1], source_type=r[2], title=r[3], text=r[4], account=r[5],
                  allowed_roles=tuple(sorted(roles.get(r[0], []))), effective=r[6], version=r[7])
            for r in rows
        ]
