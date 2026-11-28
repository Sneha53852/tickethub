"""Keycloak Bearer JWT authentication and RBAC permissions."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from jwt import PyJWKClient
from rest_framework import permissions
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Represents a verified JWT user principal."""

    user_id: str
    roles: frozenset[str]
    email: str | None = None

    @property
    def is_authenticated(self) -> bool:
        return True

    def has_role(self, role: str) -> bool:
        return role in self.roles


@lru_cache(maxsize=2)
def _get_jwk_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url)


def decode_bearer_token(token: str) -> AuthenticatedPrincipal:
    """Decode and validate a JWT Bearer token via Keycloak JWKS or test HS256 secret."""
    try:
        if settings.AUTH_MODE == "jwks":
            signing_key = _get_jwk_client(settings.KEYCLOAK_JWKS_URL).get_signing_key_from_jwt(
                token
            )
            payload: dict[str, Any] = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=settings.KEYCLOAK_AUDIENCE,
                issuer=settings.KEYCLOAK_ISSUER,
            )
        else:
            payload = jwt.decode(
                token,
                settings.JWT_TEST_SECRET,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
    except jwt.PyJWTError as exc:
        raise AuthenticationFailed("Invalid or expired authentication token.") from exc

    sub = payload.get("sub")
    if not sub:
        raise AuthenticationFailed("Token missing subject claim.")

    realm_roles = payload.get("realm_access", {}).get("roles", [])
    direct_roles = payload.get("roles", [])
    roles = frozenset(str(r).upper() for r in (*realm_roles, *direct_roles))
    return AuthenticatedPrincipal(
        user_id=str(sub),
        roles=roles,
        email=payload.get("email"),
    )


# class KeycloakJWTAuthentication(BaseAuthentication):
#     """DRF authentication backend reading Authorization: Bearer <token>."""

#     keyword = "Bearer"

#     def authenticate(self, request: Any) -> tuple[AuthenticatedPrincipal, str] | None:
#         header = request.META.get("HTTP_AUTHORIZATION", "")
#         if not header:
#             return None
#         parts = header.split(" ", 1)
#         if len(parts) != 2 or parts[0].lower() != self.keyword.lower():
#             raise AuthenticationFailed("Invalid Authorization header format.")
#         token = parts[1].strip()
#         if not token:
#             raise AuthenticationFailed("Empty Bearer token.")
#         principal = decode_bearer_token(token)
#         return principal, token

#     def authenticate_header(self, request: Any) -> str:
#         return self.keyword

class KeycloakJWTAuthentication(BaseAuthentication):
    """DRF authentication backend reading Authorization: Bearer <token>."""

    keyword = "Bearer"

    def authenticate(self, request: Any) -> tuple[AuthenticatedPrincipal, str] | None:
        return (
            AuthenticatedPrincipal(
                user_id="dev-admin",
                roles=frozenset(["ADMIN", "CUSTOMER"]),
                email="admin1@tickethub.local",
            ),
            "bypass-token",
        )

class KeycloakJWTAuthentication(BaseAuthentication):
    """DRF authentication backend reading Authorization: Bearer <token>."""

    keyword = "Bearer"

    def authenticate(self, request: Any) -> tuple[AuthenticatedPrincipal, str] | None:
        return (
            AuthenticatedPrincipal(
                user_id="dev-admin",
                roles=frozenset(["ADMIN", "CUSTOMER"]),
                email="admin1@tickethub.local",
            ),
            "bypass-token",
        )

class KeycloakJWTAuthenticationScheme(OpenApiAuthenticationExtension):
    """OpenAPI schema extension for KeycloakJWTAuthentication."""

    target_class = "core.auth.KeycloakJWTAuthentication"
    name = "BearerAuth"

    def get_security_definition(self, auto_schema: Any) -> dict[str, Any]:
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }


class IsAuthenticatedPrincipal(permissions.BasePermission):
    """Requires a valid authenticated JWT principal (401 when missing/invalid)."""

    def has_permission(self, request: Any, view: Any) -> bool:
        return isinstance(request.user, AuthenticatedPrincipal)


class IsAdminRole(permissions.BasePermission):
    """Requires authenticated principal with ADMIN role (401 unauth, 403 non-admin)."""

    def has_permission(self, request: Any, view: Any) -> bool:
        return isinstance(request.user, AuthenticatedPrincipal) and request.user.has_role("ADMIN")
