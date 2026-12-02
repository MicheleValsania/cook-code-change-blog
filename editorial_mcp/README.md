# Chefside Editorial — pilot MCP

Separate Python process, read-only, bound to localhost:8002.
Do not expose or deploy until OAuth integration and tests pass.

Required environment (store outside Git, restricted permissions):
- EDITORIAL_MCP_RESOURCE=https://cookcodechange.com/mcp
- EDITORIAL_API_BASE=https://cookcodechange.com/api/editorial/v1
- CHEFSIDE_EDITORIAL_READ_TOKEN (same dedicated secret as Django)
- EDITORIAL_OAUTH_ISSUER (exact issuer URL)
- EDITORIAL_OAUTH_CLIENT_ID (authorized ChatGPT OAuth application)
- EDITORIAL_OAUTH_OWNER_SUB (exact Auth0 user ID)

Authorization server must support MCP-compatible discovery, authorization code
with PKCE, client registration or preconfigured client, resource/audience binding,
and RS256 JWT access tokens with iss, aud, scope, azp, sub, iat, exp and permissions.
The issuer must match exactly, including its trailing slash. JWKS is fetched from
 the configured issuer.
Grant editorial:read only to the authorized owner. Do not allow arbitrary users.
Auth0 is selected; end-to-end OAuth discovery and audience negotiation still require testing.

Install in a separate virtualenv with requirements.txt, then run python server.py.
Production reverse proxy must expose /mcp and SDK protected-resource metadata
routes over HTTPS, preserving Authorization and protocol headers. Configure
trusted hosts/origins and verify discovery before enabling external access.

Acceptance: unauthorized calls rejected, wrong audience/scope/issuer rejected,
valid authorized calls succeed, expired tokens rejected (locally verified JWTs remain valid until expiry unless additional revocation checks are implemented), no write tools.
Test ChatGPT connection before adding write functionality.
