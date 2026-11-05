"""Orchestration: authenticate -> filter -> search -> generate -> cite.

The order is the point. The model call is the last step, and it only ever sees
chunks that passed the gate.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from . import gate
from .directory import Directory
from .llm import LLM, REFUSAL, MockLLM
from .models import Answer, Chunk
from .search import search
from .store import Store

TOP_K = 4


class LeakError(RuntimeError):
    """Raised if a chunk outside the user's scope reaches the model-call step."""


@dataclass
class AuditLog:
    """Records what each model call was given. Optionally appends JSON lines to a file."""
    path: Optional[str] = None
    entries: List[Dict[str, Any]] = field(default_factory=list)

    def record(self, user_id: str, role: str, question: str, chunk_ids: List[str]) -> None:
        """Append one entry."""
        entry = {"user": user_id, "role": role, "question": question, "chunks_sent": chunk_ids}
        self.entries.append(entry)
        if self.path:
            with open(self.path, "a") as f:
                f.write(json.dumps(entry) + "\n")


class RagSystem:
    """Wires the directory, store, generator and audit log together."""

    def __init__(self, directory: Directory, store: Store, llm: Optional[LLM] = None,
                 audit: Optional[AuditLog] = None) -> None:
        self.directory = directory
        self.store = store
        self.llm: LLM = llm or MockLLM()
        self.audit = audit or AuditLog()

    def ask(self, user_id: str, question: str, k: int = TOP_K) -> Answer:
        """Answer a question as a given user. Unknown users raise UnknownUser."""
        user = self.directory.get(user_id)          # 1. who is asking, right now
        scope = gate.scope_for(user)                # 2. what they may see, right now
        candidates = self.store.visible_to(scope)   # 3. filter BEFORE any search
        hits = search(question, candidates, k, self.store.account_terms())  # 4. rank allowed chunks only
        chunks: List[Chunk] = [h.chunk for h in hits]

        for c in chunks:                            # belt and braces: re-check every chunk
            if not gate.can_view(scope, c):
                raise LeakError(f"{c.id} is not visible to {user_id}")

        ids = [c.id for c in chunks]
        self.audit.record(user.id, user.role, question, ids)
        if not chunks:
            return Answer(REFUSAL, [], True, ids)   # same words whether blocked or nonexistent

        text = self.llm.generate(question, chunks)  # 5. the model sees allowed chunks only
        cited = [c for c in dict.fromkeys(re.findall(r"\[([^\[\]]+)\]", text)) if c in ids]
        refused = text.strip() == REFUSAL
        return Answer(text, [] if refused else cited, refused, ids)
