"""Hybrid search over an already-filtered candidate list.

Score = 0.6 * keyword (BM25) + 0.4 * character-trigram cosine, each scaled to 0..1.
Keyword statistics are computed over the candidates only, so a document the user
cannot see never influences scoring (no leak through term rarity).

Honest note: trigram cosine is a cheap stand-in for embeddings. It helps with
typos and word forms but not with true paraphrase.
"""

import math
import re
from collections import Counter
from typing import Dict, FrozenSet, List, Sequence

from .models import Chunk, Hit

STOPWORDS = frozenset(
    "a an and are as at be by did do does for from had has have how i in is it its of on or "
    "many much our that the their them this to was we were what when where which who whom why will with you your".split()
)
K1, B = 1.5, 0.75
TRIGRAM_ONLY_MIN = 0.35   # trigram-only matches must be this similar to count
MIN_COVERAGE = 0.5        # a keyword match must cover this share of the query's terms


def stem(token: str) -> str:
    """Very small suffix stripper so 'refunded', 'refunds' and 'promise'/'promised' match."""
    for suffix in ("ing", "ed", "es", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[: -len(suffix)]
            break
    if token.endswith("e") and len(token) > 3:
        token = token[:-1]
    return token


def tokenize(text: str) -> List[str]:
    """Lowercase, split, drop stopwords, stem."""
    raw = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())
    return [stem(t) for t in raw if t not in STOPWORDS]


def _trigrams(text: str) -> Counter:
    s = " " + re.sub(r"[^a-z0-9 ]+", " ", text.lower()) + " "
    return Counter(s[i:i + 3] for i in range(len(s) - 2))


def _cosine(a: Counter, b: Counter) -> float:
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def _searchable(c: Chunk) -> str:
    """Text used for matching. Includes the account name, which lives in metadata, not in the body."""
    return f"{c.title} {(c.account or '').replace('-', ' ')} {c.text}"


def search(query: str, candidates: Sequence[Chunk], k: int = 4,
           entity_terms: FrozenSet[str] = frozenset()) -> List[Hit]:
    """Rank candidate chunks for a query and return the top ``k`` eligible hits.

    ``entity_terms`` (account-name words) still help ranking but do not count toward the
    coverage rule: naming a customer is not evidence that a chunk answers the question.
    """
    q_tokens = tokenize(query)
    if not q_tokens or not candidates:
        return []

    docs: List[List[str]] = [tokenize(_searchable(c)) for c in candidates]
    n = len(docs)
    avg_len = sum(len(d) for d in docs) / n or 1.0
    df: Dict[str, int] = Counter(t for d in docs for t in set(d))

    topical_words = [w for w in re.findall(r"[a-z0-9]+", query.lower())
                     if w not in STOPWORDS and stem(w) not in entity_terms]
    q_tri = _trigrams(" ".join(topical_words) if topical_words else query)  # names don't count as similarity
    wanted = set(q_tokens)
    topical = wanted - entity_terms or wanted
    bm25_scores, cos_scores, coverage = [], [], []
    for chunk, d in zip(candidates, docs):
        tf = Counter(d)
        coverage.append(len(topical & set(tf)) / len(topical))
        score = 0.0
        for t in wanted:
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * tf[t] * (K1 + 1) / (tf[t] + K1 * (1 - B + B * len(d) / avg_len))
        bm25_scores.append(score)
        cos_scores.append(_cosine(q_tri, _trigrams(_searchable(chunk))))

    top_bm25 = max(bm25_scores) or 1.0
    top_cos = max(cos_scores) or 1.0
    hits = []
    for chunk, bm, cs, cov in zip(candidates, bm25_scores, cos_scores, coverage):
        keyword_ok = bm > 0 and cov >= MIN_COVERAGE
        if not keyword_ok and cs < TRIGRAM_ONLY_MIN:
            continue   # not eligible: too few query terms matched and not similar enough
        hits.append(Hit(chunk, 0.6 * bm / top_bm25 + 0.4 * cs / top_cos))
    hits.sort(key=lambda h: (-h.score, h.chunk.id))
    return hits[:k]
