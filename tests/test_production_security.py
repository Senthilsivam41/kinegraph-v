"""Exercise real signatures and public error boundaries without an external IdP."""
import asyncio
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from backend.app.api.routes import query
from backend.app.main import app
from backend.app.models import QueryRequest
from backend.ingestion import auth


@pytest.fixture
def identity(monkeypatch):
    for name, value in {"OIDC_ISSUER_URL": "https://issuer.example", "OIDC_AUDIENCE": "kinegraph",
                        "OIDC_ALLOWED_GROUP": "readers", "TRUST_PROXY_AUTH_HEADERS": False}.items():
        monkeypatch.setattr(auth.settings, name, value)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(auth, "_jwks_client", lambda: SimpleNamespace(
        get_signing_key_from_jwt=lambda token: SimpleNamespace(key=key.public_key())))
    return key


@pytest.mark.parametrize("changes,status", [({}, 200), ({"exp": 1}, 401),
    ({"iss": "https://attacker.example"}, 401), ({"aud": "other-app"}, 401),
    ({"groups": ["other-group"]}, 403), ({"sub": None}, 401)])
def test_signed_bearer_claims_are_enforced(identity, changes, status):
    claims = {"iss": "https://issuer.example", "aud": "kinegraph", "sub": "user-1",
              "exp": int(time.time()) + 60, "groups": ["readers"], **changes}
    token = jwt.encode(claims, identity, algorithm="RS256")
    request = Request({"type": "http", "headers": [(b"authorization", f"Bearer {token}".encode())]})
    if status == 200:
        assert auth.require_workspace(request) == "workspace"
    else:
        with pytest.raises(HTTPException) as error:
            auth.require_workspace(request)
        assert error.value.status_code == status


def test_wrong_signature_and_hmac_algorithm_are_rejected(identity):
    claims = {"iss": "https://issuer.example", "aud": "kinegraph", "sub": "user-1",
              "exp": int(time.time()) + 60, "groups": ["readers"]}
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    for token in [jwt.encode(claims, other_key, algorithm="RS256"),
                  jwt.encode(claims, "not-an-rsa-key" * 3, algorithm="HS256")]:
        with pytest.raises(HTTPException) as error:
            auth.require_workspace(Request({"type": "http", "headers": [
                (b"authorization", f"Bearer {token}".encode())]}))
        assert error.value.status_code == 401


def test_forged_proxy_headers_cannot_authorize_direct_api_calls(identity, monkeypatch):
    monkeypatch.setattr(auth.settings, "ENVIRONMENT", "production")
    response = TestClient(app).post("/api/v1/query/", json={"query": "test"}, headers={
        "X-Forwarded-User": "admin", "X-Forwarded-Groups": "readers"})
    assert response.status_code == 401
    edge = (Path(__file__).parents[1] / "infra/Caddyfile").read_text()
    assert edge.count("header_up -X-Forwarded-User") == 2
    assert edge.count("header_up -X-Forwarded-Groups") == 2


def test_identity_provider_outage_is_unavailable_not_invalid_credentials(identity, monkeypatch):
    client = MagicMock()
    client.get_signing_key_from_jwt.side_effect = jwt.PyJWKClientConnectionError("private URL")
    monkeypatch.setattr(auth, "_jwks_client", lambda: client)
    with pytest.raises(HTTPException) as error:
        auth.require_workspace(Request({"type": "http", "headers": [(b"authorization", b"Bearer token")]}))
    assert error.value.status_code == 503
    assert "private URL" not in error.value.detail


def test_query_failure_does_not_return_provider_exception():
    workflow = MagicMock(execute_with_answer=AsyncMock(side_effect=RuntimeError("SECRET-sentinel")))
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
        telemetry=MagicMock(), chroma=MagicMock(), neo4j=MagicMock())))
    with patch.object(query, "HybridRAGWorkflow", return_value=workflow), pytest.raises(HTTPException) as error:
        asyncio.run(query.query_system(QueryRequest(query="test question"), request))
    assert error.value.status_code == 500
    assert error.value.detail["code"] == "internal_error"
    assert error.value.detail["query_id"]
    assert "SECRET-sentinel" not in str(error.value.detail)


def test_docker_context_excludes_credentials_and_local_data():
    patterns = (Path(__file__).parents[1] / ".dockerignore").read_text().splitlines()
    assert {".env", ".env.*", ".git", "data", "venv311", "backups"} <= set(patterns)


def test_production_readiness_requires_the_document_catalog(monkeypatch):
    from backend.app.api.routes.health import readiness

    monkeypatch.setattr(auth.settings, "ENVIRONMENT", "production")
    with patch("backend.ingestion.store.check_connection", side_effect=RuntimeError("private database URL")):
        response = asyncio.run(readiness(SimpleNamespace()))
    assert response.status_code == 503
    assert b"catalog_unavailable" in response.body
    assert b"private database URL" not in response.body
