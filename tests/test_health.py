import runpy

import pytest
from fastapi.testclient import TestClient

from server import config, grammar, main
from server.main import app

LOCAL_URL = f"http://{config.HOST}:{config.PORT}"


@pytest.fixture
def client():
    return TestClient(app, base_url=LOCAL_URL)


@pytest.mark.parametrize("state", ["not installed", "starting", "running", "not running"])
def test_health_reports_the_grammar_checker(client, monkeypatch, state):
    monkeypatch.setattr(grammar, "status", lambda: state)

    assert client.get("/health").json()["grammar"] == state


def test_health_reports_each_part(client, monkeypatch):
    monkeypatch.setattr(grammar, "status", lambda: "not installed")
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "server": "running",
        "grammar": "not installed",
        "ollama": "not set up",
    }


def test_localhost_is_accepted(client):
    response = client.get("/health", headers={"Host": f"localhost:{config.PORT}"})

    assert response.status_code == 200


@pytest.mark.parametrize(
    "host",
    ["example.com", "127.0.0.1.example.com", "localhost.example.com", "192.168.1.10"],
)
def test_other_host_headers_are_refused(client, host):
    response = client.get("/health", headers={"Host": host})

    assert response.status_code == 400


def test_other_websites_are_not_given_access(client):
    response = client.get("/health", headers={"Origin": "https://example.com"})

    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_built_in_docs_are_off(client, path):
    assert client.get(path).status_code == 404


def test_server_is_only_reachable_from_this_computer():
    assert config.HOST == "127.0.0.1"
    assert "*" not in config.ALLOWED_HOSTS


def test_telemetry_stays_off_even_if_the_computer_asks_for_it(monkeypatch):
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:9")
    fresh_app = runpy.run_path(main.__file__)["app"]

    # Starting the app is the point at which FastAPI would set up exporting.
    with TestClient(fresh_app, base_url=LOCAL_URL) as client:
        assert client.get("/health").status_code == 200

    assert not any(
        fresh_app._telemetry[option]
        for option in ("tracing", "metrics", "logs", "operation_spans", "auto_configure")
    )
