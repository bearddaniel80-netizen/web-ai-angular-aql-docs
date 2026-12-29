"""Verify OAuth access tokens for the MCP server. Save as fastapi/app/security/oauth.py"""
import asyncio
import logging
import os

import jwt
from mcp.server.auth.provider import AccessToken

log = logging.getLogger(__name__)

ISSUER = os.environ.get("OAUTH_ISSUER", "http://localhost:8081/realms/aql")
JWKS_URL = os.environ.get("OAUTH_JWKS_URL", "http://keycloak:8080/realms/aql/protocol/openid-connect/certs")
RESOURCE = os.environ.get("MCP_RESOURCE_URL", "http://localhost:8000/mcp")
SCOPE = "docs:read"


class JwtVerifier:
    def __init__(self, audience: str = RESOURCE):
        self.audience = audience
        self.keys = jwt.PyJWKClient(JWKS_URL, cache_keys=True, timeout=5)

    async def verify_token(self, token: str) -> AccessToken | None:
        """Check signature, issuer, audience and expiry. None means 401."""
        try:
            key = await asyncio.to_thread(self.keys.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token, key.key, algorithms=["RS256"], issuer=ISSUER, audience=self.audience,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as error:
            log.warning("token rejected: %s", error)
            return None
        return AccessToken(
            token=token, client_id=claims.get("azp", ""), subject=claims["sub"],
            scopes=claims.get("scope", "").split(), expires_at=int(claims["exp"]), resource=self.audience, claims=claims,
        )
