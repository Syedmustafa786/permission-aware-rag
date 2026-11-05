"""User directory. Roles can change at runtime; the gate reads it on every query."""

import json
from typing import Dict, Iterable, Optional

from .models import User


class UnknownUser(KeyError):
    """Raised when a user id is not in the directory."""


class Directory:
    """In-memory user store (a real deployment would call the identity provider)."""

    def __init__(self, users: Iterable[User] = ()) -> None:
        self._users: Dict[str, User] = {u.id: u for u in users}

    @classmethod
    def from_json(cls, path: str) -> "Directory":
        """Load users from a JSON list of {id, role, accounts}."""
        with open(path) as f:
            rows = json.load(f)
        return cls(User(r["id"], r["role"], tuple(r.get("accounts", []))) for r in rows)

    def get(self, user_id: str) -> User:
        """Return the current user record or raise UnknownUser."""
        try:
            return self._users[user_id]
        except KeyError:
            raise UnknownUser(user_id) from None

    def set_role(self, user_id: str, role: str, accounts: Optional[Iterable[str]] = None) -> User:
        """Change a user's role (and optionally accounts). Takes effect on the next query."""
        old = self.get(user_id)
        new = User(old.id, role, tuple(accounts) if accounts is not None else old.accounts)
        self._users[user_id] = new
        return new
