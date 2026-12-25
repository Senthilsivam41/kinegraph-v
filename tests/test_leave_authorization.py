"""Check access to assigned leave reviews using signed synthetic tokens."""

import time
from types import SimpleNamespace
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.ingestion import auth


def test_leave_review_uses_signed_subject_and_separate_role(monkeypatch):
    identity = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    signing_key = SimpleNamespace(key=identity.public_key())
    monkeypatch.setattr(auth, "_jwks_client", lambda: SimpleNamespace(get_signing_key_from_jwt=lambda token: signing_key))
    monkeypatch.setattr(auth.settings, "OIDC_ISSUER_URL", "https://issuer.example")
    monkeypatch.setattr(auth.settings, "OIDC_AUDIENCE", "kinegraph")
    monkeypatch.setattr(auth.settings, "OIDC_ALLOWED_GROUP", "readers")
    monkeypatch.setattr(auth.settings, "TRUST_PROXY_AUTH_HEADERS", False)

    monkeypatch.setattr(auth.settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(auth.settings, "OIDC_MAINTAINER_GROUP", "maintainers")
    client = TestClient(app)
    path = "/api/v1/leave-amendments"
    headers = {"X-Forwarded-User": "forged", "X-Forwarded-Groups": "readers,maintainers"}
    with patch("backend.ingestion.leave.pending_reviews", return_value=[]) as pending:
        assert client.get(path, headers=headers).status_code == 401
        for groups, status in [(["readers"], 403), (["maintainers"], 403), (["readers", "maintainers"], 200)]:
            token = jwt.encode({
                "iss": "https://issuer.example", "aud": "kinegraph", "sub": "reviewer",
                "exp": int(time.time()) + 60, "groups": groups,
            }, identity, algorithm="RS256")
            headers["Authorization"] = f"Bearer {token}"
            assert client.get(path, headers=headers).status_code == status
        for group in ("readers", None):
            monkeypatch.setattr(auth.settings, "OIDC_MAINTAINER_GROUP", group)
            assert client.get(path, headers=headers).status_code == 503
        pending.assert_called_once_with(
            auth.Maintainer("workspace", uuid5(NAMESPACE_URL, "https://issuer.example#reviewer"))
        )
