"""Standalone MCP resource server; requires an OAuth authorization server."""
import os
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
INTROSPECTION = https_env("EDITORIAL_OAUTH_INTROSPECTION")
API = https_env("EDITORIAL_API_BASE").rstrip("/")
API_TOKEN = os.environ["CHEFSIDE_EDITORIAL_READ_TOKEN"]
CLIENT_ID = os.environ["EDITORIAL_INTROSPECTION_CLIENT_ID"]
CLIENT_SECRET = os.environ["EDITORIAL_INTROSPECTION_CLIENT_SECRET"]
SCOPE = "editorial:read"


class Verifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(
                    INTROSPECTION, data={"token": token},
                    auth=(CLIENT_ID, CLIENT_SECRET),
                )
                response.raise_for_status()
                claims = response.json()
            audience = claims.get("aud", [])
            if isinstance(audience, str):
                audience = [audience]
            scopes = claims.get("scope", "").split()
            if (claims.get("active") is not True or RESOURCE not in audience
                    or SCOPE not in scopes or claims.get("iss") != ISSUER
                    or not claims.get("client_id")):
                return None
            return AccessToken(token=token, client_id=claims["client_id"],
                               scopes=scopes, expires_at=claims.get("exp"))
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return None


mcp = FastMCP(
    "Chefside Editorial", host="127.0.0.1", port=8002,
    stateless_http=True, json_response=True,
    token_verifier=Verifier(),
    auth=AuthSettings(issuer_url=AnyHttpUrl(ISSUER),
                      resource_server_url=AnyHttpUrl(RESOURCE),
                      required_scopes=[SCOPE]),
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
