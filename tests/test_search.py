from permission_rag.models import Chunk
from permission_rag.search import search, stem, tokenize
from permission_rag.store import Store
from permission_rag.gate import Scope


def mk(i, text, account=None, roles=("exec",), title="T"):
    return Chunk(f"c{i}#0", f"c{i}", "ticket", title, text, account, roles)


def test_stemming_matches_word_forms():
    assert stem("promised") == stem("promise") == stem("promises")
    assert stem("refunds") == stem("refunded") == stem("refund")
    assert stem("sso") == "sso"


def test_tokenize_drops_stopwords_and_keeps_versions():
    assert tokenize("What is the release 4.8?") == ["releas", "4.8"]


def test_ranks_the_matching_chunk_first():
    cands = [mk(1, "Refund within 14 days of purchase."), mk(2, "Browsers supported are Chrome.")]
    hits = search("refund window", cands)
    assert hits and hits[0].chunk.id == "c1#0"


def test_no_overlap_returns_nothing():
    assert search("quantum entanglement", [mk(1, "Refund within 14 days.")]) == []


def test_empty_inputs():
    assert search("", [mk(1, "text")]) == []
    assert search("refund", []) == []


def test_coverage_rule_blocks_single_generic_word_match():
    cands = [mk(1, "Workspace admins can export data as CSV.")]
    assert search("what did we promise about data retention", cands) == []


def test_account_name_alone_does_not_make_a_chunk_relevant():
    chunk = mk(1, "Renewal discount requested.", account="birchfield-labs")
    names = frozenset({"birchfield", "lab"})
    assert search("audit log retention for Birchfield Labs", [chunk], entity_terms=names) == []


def test_k_limits_results():
    cands = [mk(i, "refund policy text") for i in range(10)]
    assert len(search("refund policy", cands, k=3)) == 3


def test_scores_do_not_depend_on_chunks_the_user_cannot_see():
    """Keyword statistics come only from the candidate list, so hidden docs can't shift scores."""
    visible = [mk(1, "refund within fourteen days"), mk(2, "refund by card")]
    before = [(h.chunk.id, round(h.score, 9)) for h in search("refund days", visible)]
    store = Store()
    store.add(visible + [mk(3, "refund refund refund refund secret", roles=("exec",))])
    scope = Scope("finance", True, ())          # finance is not in any chunk's allowed roles here
    assert store.visible_to(scope) == []
    assert [(h.chunk.id, round(h.score, 9)) for h in search("refund days", visible)] == before


def test_store_filters_by_role_and_account_in_sql():
    store = Store()
    store.add([
        mk(1, "a", account="x", roles=("account_manager",)),
        mk(2, "b", account="y", roles=("account_manager",)),
        mk(3, "c", account=None, roles=("account_manager", "contractor")),
        mk(4, "d", account="x", roles=("exec",)),
    ])
    ids = lambda s: sorted(c.id for c in store.visible_to(s))
    assert ids(Scope("account_manager", False, ("x",))) == ["c1#0", "c3#0"]
    assert ids(Scope("account_manager", False, ())) == ["c3#0"]          # no accounts: only unscoped
    assert ids(Scope("contractor", False, ("x",))) == ["c3#0"]
    assert ids(Scope("exec", True, ())) == ["c4#0"]
    assert ids(Scope("nobody", True, ())) == []


def test_store_returns_full_role_list_on_chunks():
    store = Store()
    store.add([mk(1, "a", roles=("exec", "finance"))])
    (c,) = store.visible_to(Scope("exec", True, ()))
    assert c.allowed_roles == ("exec", "finance")


def test_store_account_terms_cover_all_accounts():
    store = Store()
    store.add([mk(1, "a", account="alder-mills"), mk(2, "b", account="cedar-freight")])
    assert {"alder", "mill", "cedar", "freight"} <= store.account_terms()
