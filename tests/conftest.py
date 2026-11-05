"""Shared fixtures. Everything runs offline; nothing touches the network."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from permission_rag import build_system  # noqa: E402


@pytest.fixture(autouse=True)
def no_api_key(monkeypatch):
    """Tests must never be able to reach a real model."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def system():
    """A fresh system built from the sample data (so role changes don't leak between tests)."""
    return build_system()[0]
