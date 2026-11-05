"""Permission-aware RAG: the model never sees a chunk the user may not see."""

from .rag import RagSystem
from .system import build_system

__all__ = ["RagSystem", "build_system"]
