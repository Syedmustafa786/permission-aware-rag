"""Parse four source formats into chunks that carry access-control metadata.

Formats: tickets (JSON), policies (Markdown + front matter), chat (text export),
commitments (CSV). Messy input is counted, not hidden: see ``IngestReport``.
"""

import csv
import glob
import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .models import Chunk

ALL_ROLES = ("account_manager", "support_agent", "finance", "exec", "contractor")
TICKET_ROLES = ("account_manager", "support_agent", "exec")
COMMITMENT_ROLES = ("account_manager", "exec")
MAX_CHARS = 600
CHAT_WINDOW = 4
_CHAT_LINE = re.compile(r"^\[(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})\] #(\S+) (\S+): (.*)$")


@dataclass
class IngestReport:
    """What ingestion did, including what it dropped and why."""
    chunks: int = 0
    superseded: List[str] = field(default_factory=list)   # old policy versions dropped
    skipped_lines: int = 0                                 # unparseable chat lines
    files: Dict[str, int] = field(default_factory=dict)


def split_text(text: str, max_chars: int = MAX_CHARS) -> List[str]:
    """Split long text on sentence boundaries into pieces of at most ~max_chars."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    pieces: List[str] = []
    current = ""
    for s in sentences:
        if current and len(current) + len(s) + 1 > max_chars:
            pieces.append(current)
            current = s
        else:
            current = f"{current} {s}".strip()
    if current:
        pieces.append(current)
    return pieces


def parse_tickets(path: str) -> List[Chunk]:
    """One or more chunks per ticket. Billing-tagged tickets are also visible to finance."""
    chunks: List[Chunk] = []
    with open(path) as f:
        tickets = json.load(f)
    for t in tickets:
        roles = TICKET_ROLES + (("finance",) if "billing" in t.get("tags", []) else ())
        for n, piece in enumerate(split_text(f"{t['subject']}. {t['body']}")):
            chunks.append(Chunk(
                id=f"{t['id']}#{n}", doc_id=t["id"], source_type="ticket", title=t["subject"],
                text=piece, account=t["account"], allowed_roles=roles, effective=t["created"],
            ))
    return chunks


def _parse_front_matter(raw: str) -> Tuple[Dict[str, str], str]:
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if not match:
        raise ValueError("policy file is missing front matter")
    meta = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, match.group(2)


def parse_policy(path: str) -> List[Chunk]:
    """One chunk per ``##`` section. Front matter sets roles, version and date."""
    with open(path) as f:
        meta, body = _parse_front_matter(f.read())
    roles = tuple(r.strip() for r in meta["allowed_roles"].split(",") if r.strip())
    sections = re.split(r"^## +", body, flags=re.M)[1:]
    chunks = []
    for n, section in enumerate(sections):
        heading, _, text = section.partition("\n")
        chunks.append(Chunk(
            id=f"{meta['doc_id']}#{n}", doc_id=meta["doc_id"], source_type="policy",
            title=meta["title"], text=f"{meta['title']}, {heading.strip()}: {text.strip()}",
            account=None, allowed_roles=roles, effective=meta["effective"],
            version=int(meta.get("version", 1)),
        ))
    return chunks


def channel_rules(channel: str) -> Tuple[Optional[str], Tuple[str, ...]]:
    """Map a chat channel to (account, allowed_roles). Unknown channels are exec-only."""
    if channel.startswith("acct-"):
        return channel[len("acct-"):], TICKET_ROLES
    if channel == "general":
        return None, ALL_ROLES
    return None, ("exec",)


def parse_chat(path: str) -> Tuple[List[Chunk], int]:
    """Group chat messages per channel into windows. Returns (chunks, skipped_line_count)."""
    by_channel: Dict[str, List[Tuple[str, str]]] = {}
    skipped = 0
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            m = _CHAT_LINE.match(line)
            if not m:
                skipped += 1
                continue
            date, _time, channel, author, message = m.groups()
            by_channel.setdefault(channel, []).append((date, f"{author}: {message}"))
    chunks: List[Chunk] = []
    for channel, messages in by_channel.items():
        account, roles = channel_rules(channel)
        for n, start in enumerate(range(0, len(messages), CHAT_WINDOW)):
            window = messages[start:start + CHAT_WINDOW]
            chunks.append(Chunk(
                id=f"chat:{channel}#{n}", doc_id=f"chat:{channel}", source_type="chat",
                title=f"#{channel}", text="\n".join(m for _, m in window),
                account=account, allowed_roles=roles, effective=window[-1][0],
            ))
    return chunks, skipped


def parse_commitments(path: str) -> List[Chunk]:
    """One chunk per commitment row."""
    chunks = []
    with open(path, newline="") as f:
        for n, row in enumerate(csv.DictReader(f)):
            text = f"Commitment to {row['account']}: {row['commitment']} (owner {row['owner']})."
            chunks.append(Chunk(
                id=f"commitment:{row['account']}#{n}", doc_id=f"commitment:{row['account']}",
                source_type="commitment", title="Commitments register", text=text,
                account=row["account"], allowed_roles=COMMITMENT_ROLES, effective=row["date"],
            ))
    return chunks


def drop_superseded(chunks: List[Chunk]) -> Tuple[List[Chunk], List[str]]:
    """Keep only the newest version of each versioned policy. Stale text must not be searchable."""
    newest: Dict[str, int] = {}
    for c in chunks:
        if c.source_type == "policy":
            newest[c.doc_id] = max(newest.get(c.doc_id, 0), c.version)
    kept, dropped = [], []
    for c in chunks:
        if c.source_type == "policy" and c.version < newest[c.doc_id]:
            dropped.append(f"{c.doc_id} v{c.version}")
        else:
            kept.append(c)
    return kept, sorted(set(dropped))


def ingest_dir(data_dir: str) -> Tuple[List[Chunk], IngestReport]:
    """Ingest every supported file under ``data_dir``."""
    report = IngestReport()
    chunks: List[Chunk] = []
    for path in sorted(glob.glob(os.path.join(data_dir, "tickets", "*.json"))):
        got = parse_tickets(path)
        chunks += got
        report.files[os.path.relpath(path, data_dir)] = len(got)
    for path in sorted(glob.glob(os.path.join(data_dir, "policies", "*.md"))):
        got = parse_policy(path)
        chunks += got
        report.files[os.path.relpath(path, data_dir)] = len(got)
    for path in sorted(glob.glob(os.path.join(data_dir, "slack", "*.txt"))):
        got, skipped = parse_chat(path)
        chunks += got
        report.skipped_lines += skipped
        report.files[os.path.relpath(path, data_dir)] = len(got)
    for path in sorted(glob.glob(os.path.join(data_dir, "commitments", "*.csv"))):
        got = parse_commitments(path)
        chunks += got
        report.files[os.path.relpath(path, data_dir)] = len(got)
    chunks, report.superseded = drop_superseded(chunks)
    report.chunks = len(chunks)
    return chunks, report
