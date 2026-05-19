from fastapi.testclient import TestClient

from penny_hunter.app import app


def test_app_boots_and_routes_are_registered():
    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        stats = client.get("/stats").json()
        expected = {"total_skus", "total_observations", "alerts_last_7d", "penny_candidates_active"}
        assert expected <= stats.keys()
        # /alerts and /watch return lists; content depends on DB state (may be empty
        # in CI, populated after a real scan locally).
        assert isinstance(client.get("/alerts").json(), list)
        assert isinstance(client.get("/watch").json(), list)
