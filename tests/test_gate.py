import pytest

from permission_rag.gate import can_view, scope_for
from permission_rag.models import Chunk, User


def chunk(account=None, roles=("account_manager",)):
    return Chunk("c#0", "c", "ticket", "t", "text", account, tuple(roles))


def test_role_must_be_allowed():
    s = scope_for(User("u", "contractor"))
    assert not can_view(s, chunk(roles=("account_manager",)))


def test_account_manager_only_sees_own_accounts():
    s = scope_for(User("u", "account_manager", ("a",)))
    assert can_view(s, chunk(account="a"))
    assert not can_view(s, chunk(account="b"))


def test_unscoped_chunk_is_visible_to_any_allowed_role():
    s = scope_for(User("u", "account_manager", ()))
    assert can_view(s, chunk(account=None))


@pytest.mark.parametrize("role", ["exec", "support_agent", "finance"])
def test_all_account_roles_see_every_account_if_role_allowed(role):
    s = scope_for(User("u", role))
    assert can_view(s, chunk(account="anything", roles=(role,)))


def test_all_account_role_is_still_limited_by_role_list():
    s = scope_for(User("u", "finance"))
    assert not can_view(s, chunk(account="a", roles=("exec",)))


def test_unknown_role_is_denied_everything():
    s = scope_for(User("u", "intern", ("a",)))
    assert not can_view(s, chunk(account="a", roles=("account_manager", "exec")))
    assert not can_view(s, chunk(account=None, roles=("account_manager",)))


def test_empty_allowed_roles_means_nobody():
    for role in ("exec", "account_manager", "contractor"):
        assert not can_view(scope_for(User("u", role)), chunk(roles=()))
