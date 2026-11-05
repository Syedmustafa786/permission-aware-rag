"""The permission gate.

One rule, applied before retrieval: a user may see a chunk only if
  (a) their role is in the chunk's ``allowed_roles``, and
  (b) the chunk is not tied to an account, OR the user's role sees every
      account, OR the chunk's account is one of the user's own accounts.

Deny by default: an unknown role matches nothing.
"""

from dataclasses import dataclass
from typing import Tuple

from .models import Chunk, User

# Roles that are not limited to their own accounts (they are still limited by role).
ALL_ACCOUNT_ROLES = frozenset({"exec", "support_agent", "finance"})


@dataclass(frozen=True)
class Scope:
    """What a user may see, computed fresh from the directory on every query."""
    role: str
    all_accounts: bool
    accounts: Tuple[str, ...]


def scope_for(user: User) -> Scope:
    """Build the user's current scope."""
    return Scope(
        role=user.role,
        all_accounts=user.role in ALL_ACCOUNT_ROLES,
        accounts=tuple(user.accounts),
    )


def can_view(scope: Scope, chunk: Chunk) -> bool:
    """True if this scope may see this chunk."""
    if scope.role not in chunk.allowed_roles:
        return False
    return chunk.account is None or scope.all_accounts or chunk.account in scope.accounts
