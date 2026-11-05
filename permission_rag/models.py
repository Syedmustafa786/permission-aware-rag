"""Plain data types shared across the package."""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class User:
    """A person asking questions. ``accounts`` only matters for account-scoped roles."""
    id: str
    role: str
    accounts: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Chunk:
    """A searchable piece of a source document, with its access-control metadata."""
    id: str                          # e.g. "T-1001#0"
    doc_id: str                      # e.g. "T-1001", "refund-policy", "chat:general"
    source_type: str                 # ticket | policy | chat | commitment
    title: str
    text: str
    account: Optional[str]           # None = not tied to a customer account
    allowed_roles: Tuple[str, ...]
    effective: str = ""              # ISO date of the source, "" if unknown
    version: int = 1


@dataclass
class Hit:
    """A chunk with its retrieval score."""
    chunk: Chunk
    score: float


@dataclass
class Answer:
    """What the system returns for one question."""
    text: str
    citations: List[str] = field(default_factory=list)
    refused: bool = False
    chunk_ids_sent: List[str] = field(default_factory=list)  # exactly what the model saw
