"""Fail-closed authorization for the single-workspace ingestion API."""

from functools import lru_cache
from typing import NamedTuple
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException, Request

from backend.core.config import settings


class Maintainer(NamedTuple):
    tenant_id: str
    actor_id: UUID


@lru_cache(maxsize=1)
def _jwks_client():
    import jwt

    if not settings.OIDC_JWKS_URL or not settings.OIDC_JWKS_URL.startswith("https://"):
        raise RuntimeError("An HTTPS OIDC_JWKS_URL is required")
    return jwt.PyJWKClient(settings.OIDC_JWKS_URL, timeout=5)


def require_workspace(request: Request) -> str:
    """Return the single workspace key after group authorization."""
    allowed = settings.OIDC_ALLOWED_GROUP
    if not allowed or not settings.OIDC_ISSUER_URL or not settings.OIDC_AUDIENCE:
        raise HTTPException(status_code=503, detail="OIDC authorization is not configured")
    authorization = request.headers.get("authorization", "")
    scheme, separator, token = authorization.partition(" ")
    if separator and scheme.lower() == "bearer":
        import jwt

        token = token.strip()
        try:
            claims = jwt.decode(
                token,
                _jwks_client().get_signing_key_from_jwt(token).key,
                algorithms=["RS256", "ES256"],
                issuer=settings.OIDC_ISSUER_URL,
                audience=settings.OIDC_AUDIENCE,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWKClientConnectionError as exc:
            raise HTTPException(status_code=503, detail="Identity provider is unavailable") from exc
        except jwt.PyJWTError as exc:
            raise HTTPException(status_code=401, detail="Invalid OIDC bearer token") from exc
        subject = claims["sub"]
        groups = claims.get(settings.OIDC_GROUP_CLAIM, [])
    elif authorization:
        raise HTTPException(status_code=401, detail="Unsupported authorization scheme")
    elif settings.TRUST_PROXY_AUTH_HEADERS:
        subject = request.headers.get("x-forwarded-user")
        groups = [group.strip() for group in request.headers.get("x-forwarded-groups", "").split(",")]
    else:
        raise HTTPException(status_code=401, detail="OIDC bearer token required")
    if not isinstance(subject, str) or not subject.strip():
        raise HTTPException(status_code=401, detail="Sign-in required")
    if isinstance(groups, str):
        groups = [groups]
    if not isinstance(groups, list) or allowed not in groups:
        raise HTTPException(status_code=403, detail="Workspace group required")
    request.state.workspace_identity = (subject, groups)
    return "workspace"


class Reviewer(NamedTuple):
    tenant_id: str
    actor_id: UUID
    maintainer: bool
    creator: bool


def require_reviewer(request: Request) -> Reviewer:
    workspace = getattr(request.state, "workspace", None) or require_workspace(request)
    subject, groups = request.state.workspace_identity
    group = settings.OIDC_MAINTAINER_GROUP
    if not group or not group.strip() or group == settings.OIDC_ALLOWED_GROUP:
        raise HTTPException(status_code=503, detail="Maintainer access is not configured")
    creator = settings.OIDC_CREATOR_GROUP
    can_review = bool(creator and creator.strip() and creator not in (group, settings.OIDC_ALLOWED_GROUP)
                      and creator in groups)
    if group not in groups and not can_review:
        raise HTTPException(403, "Review access required")
    actor = uuid5(NAMESPACE_URL, f"{settings.OIDC_ISSUER_URL}#{subject}")
    return Reviewer(workspace, actor, group in groups, can_review)


def require_maintainer(request: Request) -> Maintainer:
    reviewer = require_reviewer(request)
    if not reviewer.maintainer:
        raise HTTPException(403, "Maintainer access required")
    return Maintainer(reviewer.tenant_id, reviewer.actor_id)
