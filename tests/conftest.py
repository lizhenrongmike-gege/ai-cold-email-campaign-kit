import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _no_vertex_creds(monkeypatch):
    """Structural offline guard: no test sees live Vertex creds from a developer's .env unless it
    sets them itself. Keeps 'zero live calls in tests' from depending on every future run_draft test
    remembering web=False. A test that needs creds (e.g. the web=True founder-research path) just
    monkeypatch.setenv them in its own body — that runs after this fixture, so it still wins."""
    monkeypatch.delenv("VERTEX_PROJECT_ID", raising=False)
    monkeypatch.delenv("VERTEX_ENGINE_ID", raising=False)
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    monkeypatch.delenv("APOLLO_API_KEY", raising=False)   # Stage-3 Apollo: no live calls in tests
