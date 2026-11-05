import json
import textwrap

import pytest

from permission_rag import ingest
from permission_rag.models import Chunk


def test_split_text_respects_limit_and_keeps_all_text():
    text = " ".join(f"Sentence number {i} is here." for i in range(60))
    pieces = ingest.split_text(text, max_chars=200)
    assert len(pieces) > 3 and all(len(p) <= 200 for p in pieces)
    assert " ".join(pieces) == text


def test_ticket_roles_and_billing_tag(tmp_path):
    f = tmp_path / "t.json"
    f.write_text(json.dumps([
        {"id": "T-1", "account": "a", "subject": "S", "created": "2026-01-01", "tags": [], "body": "Body."},
        {"id": "T-2", "account": "a", "subject": "S", "created": "2026-01-01", "tags": ["billing"], "body": "Body."},
    ]))
    by_id = {c.doc_id: c for c in ingest.parse_tickets(str(f))}
    assert "finance" not in by_id["T-1"].allowed_roles
    assert "finance" in by_id["T-2"].allowed_roles
    assert by_id["T-1"].account == "a"


def test_policy_front_matter_sections_and_roles(tmp_path):
    f = tmp_path / "p.md"
    f.write_text(textwrap.dedent("""\
        ---
        doc_id: pol
        title: Pol
        version: 3
        effective: 2026-01-01
        allowed_roles: exec, finance
        ---
        # Pol
        ## One
        First.
        ## Two
        Second.
        """))
    chunks = ingest.parse_policy(str(f))
    assert [c.id for c in chunks] == ["pol#0", "pol#1"]
    assert chunks[0].allowed_roles == ("exec", "finance") and chunks[0].version == 3
    assert chunks[0].account is None and "First." in chunks[0].text


def test_policy_without_front_matter_is_rejected(tmp_path):
    f = tmp_path / "bad.md"
    f.write_text("# no front matter\n## A\ntext")
    with pytest.raises(ValueError):
        ingest.parse_policy(str(f))


def test_chat_channel_rules():
    assert ingest.channel_rules("acct-foo-bar") == ("foo-bar", ingest.TICKET_ROLES)
    assert ingest.channel_rules("general") == (None, ingest.ALL_ROLES)
    assert ingest.channel_rules("exec-private") == (None, ("exec",))
    assert ingest.channel_rules("some-new-channel") == (None, ("exec",))   # unknown = most restrictive


def test_chat_parsing_windows_and_bad_lines(tmp_path):
    f = tmp_path / "c.txt"
    lines = [f"[2026-01-0{i} 10:00] #acct-x u: msg {i}" for i in range(1, 6)]
    f.write_text("\n".join(lines) + "\nnot a chat line\n\n")
    chunks, skipped = ingest.parse_chat(str(f))
    assert skipped == 1
    assert len(chunks) == 2                       # 5 messages, window of 4
    assert all(c.account == "x" for c in chunks)


def test_commitments_csv_with_quoted_commas(tmp_path):
    f = tmp_path / "c.csv"
    f.write_text('account,date,commitment,owner,source\na,2026-01-01,"Credit of $2,160 soon",o,T-1\n')
    (c,) = ingest.parse_commitments(str(f))
    assert "$2,160" in c.text and c.account == "a"
    assert set(c.allowed_roles) == {"account_manager", "exec"}


def test_superseded_policy_versions_are_dropped():
    old = Chunk("p#0", "p", "policy", "P", "30 days", None, ("exec",), version=1)
    new = Chunk("p#0", "p", "policy", "P", "14 days", None, ("exec",), version=2)
    other = Chunk("t#0", "t", "ticket", "T", "x", "a", ("exec",))
    kept, dropped = ingest.drop_superseded([old, new, other])
    assert new in kept and old not in kept and other in kept
    assert dropped == ["p v1"]


def test_sample_data_ingests_cleanly():
    chunks, report = ingest.ingest_dir("data")
    assert report.chunks == len(chunks) == 38
    assert report.superseded == ["refund-policy v1"]
    assert report.skipped_lines == 1
    assert {c.source_type for c in chunks} == {"ticket", "policy", "chat", "commitment"}
    assert not any("30 days" in c.text for c in chunks)
