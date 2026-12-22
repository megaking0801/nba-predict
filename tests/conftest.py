"""Shared fixtures. Every public-site build runs the season simulation; the tests use small counts so that the suite
stays fast. A test that compares real page numbers asks for `full_sims`."""
from __future__ import annotations

import pytest


@pytest.fixture
def full_sims():
    """Marks a test that needs the real simulation counts."""


@pytest.fixture(autouse=True)
def _small_simulations(request, monkeypatch):
    if request.path.name.startswith(("test_public_", "test_site_public")) and "full_sims" not in request.fixturenames:
        from webui.public import outlook
        monkeypatch.setattr(outlook, "N_SIMS", 300)
        monkeypatch.setattr(outlook, "TREND_SIMS", 100)
        monkeypatch.setattr(outlook, "SWING_SIMS", 100)
