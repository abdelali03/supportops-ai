"""Static per-user bearer tokens for this portfolio deployment."""
import secrets

from fastapi import HTTPException, Request


def identify_principal(authorization: str, settings) -> str | None:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() == "bearer" and token:
        for user_id, expected in settings.api_tokens.items():
            if secrets.compare_digest(token.encode(), expected.get_secret_value().encode()):
                return user_id
    return None


def get_principal(request: Request) -> str:
    principal = identify_principal(request.headers.get("authorization", ""), request.app.state.settings)
    if principal is not None:
        return principal
    raise HTTPException(401, "Valid bearer token required", headers={"WWW-Authenticate": "Bearer"})
