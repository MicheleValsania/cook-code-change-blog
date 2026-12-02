"""Standalone MCP resource server; requires an OAuth authorization server."""
import os
import asyncio
import jwt
from urllib.parse import urlparse

import httpx
from pydantic import AnyHttpUrl
from mcp.server.fastmcp import FastMCP
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.types import ToolAnnotations


def https_env(name):
    value = os.environ[name]
    if urlparse(value).scheme != "https" or not urlparse(value).hostname:
        raise ValueError(f"{name} must be an HTTPS URL")
    return value


RESOURCE = https_env("EDITORIAL_MCP_RESOURCE")
ISSUER = https_env("EDITORIAL_OAUTH_ISSUER")
JWKS = jwt.PyJWKClient(ISSUER.rstrip("/") + "/.well-known/jwks.json", timeout=5)
API = https_env("EDITORIAL_API_BASE").rstrip("/")
API_TOKEN = os.environ["CHEFSIDE_EDITORIAL_READ_TOKEN"]
CLIENT_ID = os.environ["EDITORIAL_OAUTH_CLIENT_ID"]
OWNER_SUB = os.environ["EDITORIAL_OAUTH_OWNER_SUB"]
SCOPE = "editorial:read"


class Verifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            key = await asyncio.to_thread(JWKS.get_signing_key_from_jwt, token)
            claims = jwt.decode(token, key.key, algorithms=["RS256"],
                                audience=RESOURCE, issuer=ISSUER,
                                options={"require": ["exp", "iat", "iss", "aud", "sub"]})
            scopes = claims.get("scope", "").split()
            permissions = claims.get("permissions", [])
            if (claims.get("sub") != OWNER_SUB
                    or claims.get("azp") != CLIENT_ID
                    or SCOPE not in scopes
                    or not isinstance(permissions, list)
                    or SCOPE not in permissions):
                return None
            return AccessToken(token=token, client_id=CLIENT_ID,
                               scopes=scopes, expires_at=claims["exp"])
        except (jwt.PyJWTError, ValueError, TypeError, AttributeError, OSError):
            return None


mcp = FastMCP(
    "Chefside Editorial", host="127.0.0.1", port=8002,
    stateless_http=True, json_response=True,
    token_verifier=Verifier(),
    auth=AuthSettings(issuer_url=AnyHttpUrl(ISSUER),
                      resource_server_url=AnyHttpUrl(RESOURCE),
                      required_scopes=[SCOPE],
                      # Verifier enforces audience=RESOURCE in jwt.decode.
                      validate_token_resource=False),
)

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                            idempotentHint=True, openWorldHint=False)


async def read(path, params=None):
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(API + path, params=params,
                                    headers={"Authorization": "Bearer " + API_TOKEN})
        response.raise_for_status()
        return response.json()


@mcp.tool(annotations=READ_ONLY)
async def list_posts(page: int = 1) -> dict:
    """List editorial articles, 25 per page."""
    return await read("/posts/", {"page": max(1, page)})


@mcp.tool(annotations=READ_ONLY)
async def get_post(post_id: int) -> dict:
    """Read an article by its numeric ID, including HTML and SEO."""
    if post_id < 1:
        raise ValueError("Invalid article ID")
    return await read(f"/posts/{post_id}/")


@mcp.tool(annotations=READ_ONLY)
async def list_projects() -> dict:
    """List projects displayed on the homepage."""
    return await read("/projects/")


@mcp.tool(annotations=READ_ONLY)
async def list_pages() -> dict:
    """Read homepage and rubric introductions."""
    return await read("/pages/")


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
