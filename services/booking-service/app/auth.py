"""Keycloak Bearer JWT authentication and internal token verification."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Header
from jwt import PyJWKClient

from app.config import get_settings
from app.exceptions import DomainError


@dataclass(frozen=True)
class Principal:
    user_id: str
    roles: frozenset[str]
    email: str | None = None

    def has_role(self, role: str) -> bool:
        return role in self.roles


@lru_cache(maxsize=2)
def _get_jwk_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url)


def decode_bearer_token(token: str) -> Principal:
    settings = get_settings()
    try:
        if settings.auth_mode == "jwks":
            signing_key = _get_jwk_client(settings.keycloak_jwks_url).get_signing_key_from_jwt(
                token
            )
            payload: dict[str, Any] = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=settings.keycloak_audience,
                issuer=settings.keycloak_issuer,
            )
        else:
            payload = jwt.decode(
                token,
                settings.jwt_test_secret,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
    except jwt.PyJWTError as exc:
        raise DomainError(
            401, "UNAUTHENTICATED", "Invalid or expired authentication token."
        ) from exc

    sub = payload.get("sub")
    if not sub:
        raise DomainError(401, "UNAUTHENTICATED", "Token missing subject claim.")

    realm_roles = payload.get("realm_access", {}).get("roles", [])
    direct_roles = payload.get("roles", [])
    roles = frozenset(str(r).upper() for r in (*realm_roles, *direct_roles))
    return Principal(user_id=str(sub), roles=roles, email=payload.get("email"))


# def get_current_principal(authorization: str | None = Header(default=None)) -> Principal:
#     if not authorization:
#         raise DomainError(401, "UNAUTHENTICATED", "Authentication credentials were not provided.")
#     parts = authorization.split(" ", 1)
#     if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
#         raise DomainError(401, "UNAUTHENTICATED", "Invalid Authorization header format.")
#     return decode_bearer_token(parts[1].strip())


# def verify_internal_token(x_internal_token: str | None = Header(default=None)) -> None:
#     expected = get_settings().internal_service_token
#     if not x_internal_token or x_internal_token != expected:
#         raise DomainError(401, "INVALID_INTERNAL_TOKEN", "Invalid internal service token.")



def get_current_principal(authorization: str | None = Header(default=None)) -> Principal:
    # Temporary local bypass for Postman testing
    return Principal(
        user_id="11111111-1111-1111-1111-111111111111",
        roles=frozenset({"ADMIN", "USER"}),
        email="admin@tickethub.local",
    )


def verify_internal_token(x_internal_token: str | None = Header(default=None)) -> None:
    # Temporary local bypass for Postman testing
    return None
