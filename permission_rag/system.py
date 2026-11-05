"""Convenience builder: load the sample data into a ready-to-use RagSystem."""

import os
from typing import Optional, Tuple

from .directory import Directory
from .ingest import IngestReport, ingest_dir
from .llm import LLM
from .rag import RagSystem
from .store import Store

DEFAULT_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def build_system(data_dir: str = DEFAULT_DATA, llm: Optional[LLM] = None) -> Tuple[RagSystem, IngestReport]:
    """Ingest ``data_dir`` and return (system, ingest report)."""
    chunks, report = ingest_dir(data_dir)
    store = Store()
    store.add(chunks)
    directory = Directory.from_json(os.path.join(data_dir, "users.json"))
    return RagSystem(directory, store, llm), report
