# Chefside Editorial — pilot MCP

Separate Python process, read-only, bound to localhost:8002.
Do not expose or deploy until OAuth integration and tests pass.

Required environment (store outside Git, restricted permissions):
- EDITORIAL_MCP_RESOURCE=https://cookcodechange.com/mcp
- EDITORIAL_API_BASE=https://cookcodechange.com/api/editorial/v1
- CHEFSIDE_EDITORIAL_READ_TOKEN (same dedicated secret as Django)
- EDITORIAL_OAUTH_ISSUER (exact issuer URL)
- EDITORIAL_OAUTH_INTROSPECTION (HTTPS RFC 7662 endpoint)
- EDITORIAL_INTROSPECTION_CLIENT_ID
- EDITORIAL_INTROSPECTION_CLIENT_SECRET

Authorization server must support MCP-compatible discovery, authorization code
with PKCE, client registration or preconfigured client, resource/audience binding,
and introspection returning active, iss, aud, scope, client_id and exp.
Grant editorial:read only to the authorized owner. Do not allow arbitrary users.
Provider selection and compatibility are pending; no OAuth server is included.

Install in a separate virtualenv with requirements.txt, then run python server.py.
Production reverse proxy must expose /mcp and SDK protected-resource metadata
routes over HTTPS, preserving Authorization and protocol headers. Configure
trusted hosts/origins and verify discovery before enabling external access.

Acceptance: unauthorized calls rejected, wrong audience/scope/issuer rejected,
valid authorized calls succeed, expired/revoked tokens rejected, no write tools.
Test ChatGPT connection before adding write functionality.
