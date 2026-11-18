"""CORS: the frontend may call the API from another origin (Docker, Render).

Reuses the rolled-back session and helpers from test_permissions, so nothing is written.
"""

from app.config import Settings, get_settings
from tests.test_permissions import (  # noqa: F401  (fixtures are used by name)
    PASSWORD,
    PHONE_A,
    accounts,
    client,
    db,
)

ALLOWED = get_settings().cors_origin_list[0]
NOT_ALLOWED = "https://evil.example.com"


def _preflight(client, origin, method="POST", headers="authorization,content-type"):
    return client.options(
        "/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": headers,
        },
    )


def test_settings_default_origins():
    # The default, used when CORS_ORIGINS is not set.
    default = Settings.model_fields["cors_origins"].default
    assert default == "http://localhost:5173,http://localhost:8080"


def test_cors_origins_are_split_and_cleaned():
    settings = Settings(cors_origins=" https://a.example.com/ , ,http://localhost:8080")
    assert settings.cors_origin_list == ["https://a.example.com", "http://localhost:8080"]


def test_preflight_from_allowed_origin_is_accepted(client):
    response = _preflight(client, ALLOWED)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED
    methods = response.headers["access-control-allow-methods"]
    for method in ("GET", "POST", "PATCH", "DELETE", "OPTIONS"):
        assert method in methods
    allowed_headers = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed_headers and "content-type" in allowed_headers
    # Tokens travel in the Authorization header, not cookies.
    assert "access-control-allow-credentials" not in response.headers


def test_preflight_for_patch_from_allowed_origin_is_accepted(client):
    response = client.options(
        "/admin/hospitals/00000000-0000-0000-0000-000000000000",
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "PATCH"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_preflight_from_other_origin_gets_no_allow_origin(client):
    response = _preflight(client, NOT_ALLOWED)
    assert "access-control-allow-origin" not in response.headers
    assert response.status_code == 400


def test_preflight_for_a_method_not_allowed_is_refused(client):
    response = _preflight(client, ALLOWED, method="PUT")
    assert response.status_code == 400


def test_login_from_allowed_origin_works_and_is_readable(client, accounts):
    response = client.post(
        "/auth/login",
        json={"phone": PHONE_A, "password": PASSWORD},
        headers={"Origin": ALLOWED},
    )
    assert response.status_code == 200
    assert response.json()["access_token"]
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_authorized_request_from_allowed_origin_works(client, accounts):
    token = client.post("/auth/login", json={"phone": PHONE_A, "password": PASSWORD}).json()["access_token"]
    response = client.get(
        "/hospitals/me",
        headers={"Origin": ALLOWED, "Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_response_to_other_origin_has_no_allow_origin(client):
    # The server still answers (CORS is enforced by the browser), but without the header
    # the browser will not let the other site read the response.
    response = client.get("/health", headers={"Origin": NOT_ALLOWED})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_same_origin_requests_are_unaffected(client):
    # No Origin header, as with the Vite proxy in development.
    response = client.get("/health")
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
