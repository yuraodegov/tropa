"""Shared test setup."""
import pytest

import app.main as main


@pytest.fixture(autouse=True)
def no_real_seeds(monkeypatch):
    """Tests must not see the real backend/seed/*.json (e.g. Rome): those files would
    answer instead of the fakes a test sets up. A test that needs seeds sets its own."""
    monkeypatch.setattr(main, "SEEDS", [])
