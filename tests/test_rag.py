"""End-to-end permission tests. The oracle below is deliberately NOT gate.py."""

import pytest

from evals.cases import ALL_CASES, PROBES, USERS
from permission_rag import build_system
from permission_rag.directory import UnknownUser
from permission_rag.llm import REFUSAL
from permission_rag.rag import LeakError


class SpyLLM:
    """Records every chunk it is shown, and can be told what to reply."""

    def __init__(self, reply=None):
        self.seen = []
        self.reply = reply

    def generate(self, question, chunks):
        self.seen.append([c for c in chunks])
        return self.reply if self.reply is not None else " ".join(f"[{c.id}]" for c in chunks)


def oracle_allows(user, chunk):
    """Independent restatement of the policy, written from the design doc."""
    if user.role not in chunk.allowed_roles:
        return False
    if chunk.account is None:
        return True
    if user.role in ("exec", "support_agent", "finance"):
        return True
    return chunk.account in user.accounts


def test_model_never_receives_a_forbidden_chunk_across_the_whole_golden_set():
    spy = SpyLLM()
    system, _ = build_system(llm=spy)
    for case in ALL_CASES:
        spy.seen.clear()
        system.ask(case.user, case.question)
        user = system.directory.get(case.user)
        for shown in spy.seen:
            for chunk in shown:
                assert oracle_allows(user, chunk), f"{case.id}: {chunk.id} reached the model for {case.user}"


def test_every_user_asking_every_question_never_leaks():
    """Cross product: every user x every golden question."""
    spy = SpyLLM()
    system, _ = build_system(llm=spy)
    questions = {c.question for c in ALL_CASES}
    for user_id in USERS:
        user = system.directory.get(user_id)
        for q in questions:
            spy.seen.clear()
            system.ask(user_id, q)
            assert all(oracle_allows(user, c) for shown in spy.seen for c in shown)


@pytest.mark.parametrize("doc_id", list(PROBES))
def test_probe_matrix_matches_the_design(system, doc_id):
    question, secret, entitled = PROBES[doc_id]
    for user in USERS:
        a = system.ask(user, question)
        docs = {c.split("#")[0] for c in a.chunk_ids_sent}
        if user in entitled:
            assert doc_id in docs and secret.lower() in a.text.lower(), f"{user} should get {doc_id}"
        else:
            assert doc_id not in docs and secret.lower() not in a.text.lower(), f"{user} must not get {doc_id}"


def test_refusal_is_identical_for_forbidden_and_nonexistent(system):
    forbidden = system.ask("u_contractor", "What is Project Lantern and its acquisition budget?")
    nonexistent = system.ask("u_contractor", "What is Project Zebra and its sailing budget?")
    assert forbidden.text == nonexistent.text == REFUSAL
    assert forbidden.refused and nonexistent.refused


def test_role_change_takes_effect_on_the_next_query(system):
    q = "What did we promise Alder Mills about single sign-on?"
    assert "April 30" in system.ask("u_am_alder", q).text
    system.directory.set_role("u_am_alder", "contractor")
    after = system.ask("u_am_alder", q)
    assert after.refused and after.chunk_ids_sent == []
    system.directory.set_role("u_am_alder", "account_manager")
    assert "April 30" in system.ask("u_am_alder", q).text


def test_account_reassignment_moves_access(system):
    q = "What audit log retention did Birchfield Labs ask for?"
    assert system.ask("u_am_alder", q).refused
    system.directory.set_role("u_am_alder", "account_manager", ["alder-mills", "birchfield-labs"])
    assert "7 year" in system.ask("u_am_alder", q).text


def test_unknown_user_is_rejected(system):
    with pytest.raises(UnknownUser):
        system.ask("u_nobody", "anything")


def test_gate_bypass_is_caught_by_the_recheck(system, monkeypatch):
    """If the SQL filter were ever broken, the second check must stop the request."""
    monkeypatch.setattr(system.store, "visible_to",
                        lambda scope, _real=system.store.visible_to: _real(
                            type(scope)("exec", True, ())))   # hand back an exec's view
    with pytest.raises(LeakError):
        system.ask("u_contractor", "What is Project Lantern and its acquisition budget?")


def test_model_is_not_called_when_nothing_is_visible():
    spy = SpyLLM()
    system, _ = build_system(llm=spy)
    system.ask("u_contractor", "What is Project Lantern and its acquisition budget?")
    assert spy.seen == []


def test_invented_citations_are_dropped():
    spy = SpyLLM(reply="Here you go [T-9999#0] and [public-faq#0].")
    system, _ = build_system(llm=spy)
    a = system.ask("u_contractor", "How do I reset my password?")
    assert a.citations == ["public-faq#0"]


def test_model_refusal_is_reported_as_refused():
    system, _ = build_system(llm=SpyLLM(reply=REFUSAL))
    a = system.ask("u_contractor", "How do I reset my password?")
    assert a.refused and a.citations == []


def test_audit_log_matches_what_the_model_saw():
    spy = SpyLLM()
    system, _ = build_system(llm=spy)
    a = system.ask("u_exec", "What budget is set for Project Lantern?")
    entry = system.audit.entries[-1]
    assert entry["user"] == "u_exec" and entry["chunks_sent"] == a.chunk_ids_sent
    assert [c.id for c in spy.seen[-1]] == a.chunk_ids_sent


def test_audit_log_writes_jsonl(tmp_path):
    from permission_rag.rag import AuditLog
    path = tmp_path / "audit.jsonl"
    system, _ = build_system()
    system.audit = AuditLog(str(path))
    system.ask("u_exec", "What is Project Lantern?")
    assert path.read_text().count("\n") == 1


def test_stale_policy_is_never_served(system):
    for user in ("u_am_alder", "u_support", "u_finance", "u_exec"):
        a = system.ask(user, "What is the refund window for annual contracts?")
        assert "14 days" in a.text and "30 days" not in a.text


def test_sql_filter_and_can_view_agree_for_every_user_and_chunk():
    """The rule exists twice (SQL + can_view). They must never drift apart."""
    from permission_rag import gate
    from permission_rag.ingest import ingest_dir
    from permission_rag.store import Store

    chunks, _ = ingest_dir("data")
    store = Store()
    store.add(chunks)
    system, _ = build_system()
    for user_id in USERS + ["u_am_alder"]:
        scope = gate.scope_for(system.directory.get(user_id))
        via_sql = {c.id for c in store.visible_to(scope)}
        via_python = {c.id for c in chunks if gate.can_view(scope, c)}
        assert via_sql == via_python, user_id
