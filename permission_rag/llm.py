"""Answer generators. Both receive ONLY chunks the user is allowed to see."""

import os
import re
from typing import List, Protocol, Sequence

from .models import Chunk
from .search import tokenize

REFUSAL = "I can't find that in the documents you have access to."


class LLM(Protocol):
    """Anything that can turn (question, allowed chunks) into answer text."""

    def generate(self, question: str, chunks: Sequence[Chunk]) -> str:
        """Return answer text citing chunk ids like [T-1001#0]."""


class MockLLM:
    """Offline, deterministic, extractive. Quotes the top chunk (if short) plus the best
    sentence from the next one.

    It is not a language model: it cannot reason, merge sources or notice
    conflicts. Because it simply quotes retrieved text, "answer contains the facts"
    mostly restates whether retrieval worked. It exists so the pipeline runs with no API key.
    """

    def __init__(self, max_sentences: int = 2) -> None:
        self.max_sentences = max_sentences

    def generate(self, question: str, chunks: Sequence[Chunk]) -> str:
        """Pick the best-overlapping sentence per chunk, in retrieval order."""
        q = set(tokenize(question))
        picked: List[str] = []
        for rank, chunk in enumerate(chunks):
            if rank == 0 and len(chunk.text) <= 450 and q & set(tokenize(chunk.text)):
                picked.append(f"{chunk.text.replace(chr(10), ' ')} [{chunk.id}]")
                continue
            best, best_score = "", 0
            for line in chunk.text.splitlines():
                for sentence in re.split(r"(?<=[.!?])\s+", line):
                    score = len(q & set(tokenize(sentence)))
                    if score > best_score:
                        best, best_score = sentence.strip(), score
            if best:
                picked.append(f"{best} [{chunk.id}]")
            if len(picked) >= self.max_sentences:
                break
        return " ".join(picked) if picked else REFUSAL


class AnthropicLLM:
    """Real model adapter. Needs the ``anthropic`` package and ANTHROPIC_API_KEY.

    NOT exercised by the test suite or eval (no network, no key). Treat as untested.
    """

    def __init__(self, model: str = "") -> None:
        import anthropic  # imported lazily so offline use needs no SDK

        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self.client = anthropic.Anthropic(api_key=key)
        self.model = model or os.environ.get("RAG_MODEL", "claude-sonnet-5-5")

    def generate(self, question: str, chunks: Sequence[Chunk]) -> str:
        """Ask the model to answer strictly from the supplied chunks."""
        context = "\n\n".join(f"[{c.id}] {c.text}" for c in chunks)
        system = (
            "Answer only from the context. Cite sources like [chunk_id]. "
            f"If the context does not contain the answer, reply exactly: {REFUSAL}"
        )
        reply = self.client.messages.create(
            model=self.model, max_tokens=500, system=system,
            messages=[{"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"}],
        )
        return "".join(b.text for b in reply.content if getattr(b, "type", "") == "text")
