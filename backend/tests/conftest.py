"""Shared test setup."""
import pytest

import app.main as main


@pytest.fixture(autouse=True)
def no_real_seeds(monkeypatch):
    """Tests must not see the real backend/seed/*.json (e.g. Rome): those files would
    answer instead of the fakes a test sets up. A test that needs seeds sets its own."""
    monkeypatch.setattr(main, "SEEDS", [])


@pytest.fixture(autouse=True)
def no_walking_paths(monkeypatch):
    """No calls to the real routing server from tests; test_walking turns it on itself."""
    monkeypatch.setenv("WALK_PATHS", "0")
