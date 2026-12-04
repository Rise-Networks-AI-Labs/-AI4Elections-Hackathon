"""Shared test settings."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_embedding_model(tmp_path_factory, monkeypatch):
    """Tests run offline: claim matching uses the wording-only baseline unless a test passes its own
    embedder. A model downloaded into data/models is never picked up by accident."""
    monkeypatch.setenv("ERI_MODELS", str(tmp_path_factory.mktemp("no-models")))
