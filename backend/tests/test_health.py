from fastapi.testclient import TestClient

from app.main import app, create_app


client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "llm_provider" in data


def test_unhandled_exception_preserves_cors_headers() -> None:
    isolated_app = create_app()

    @isolated_app.get("/_boom_test")
    def _boom() -> None:
        raise RuntimeError("unexpected failure")

    local_client = TestClient(isolated_app, raise_server_exceptions=False)
    response = local_client.get(
        "/_boom_test",
        headers={"Origin": "https://localhost"},
    )
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert response.headers.get("access-control-allow-origin") == "https://localhost"
