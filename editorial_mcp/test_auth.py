import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

with patch.dict(os.environ, {
    "EDITORIAL_MCP_RESOURCE": "https://example.com/mcp",
    "EDITORIAL_OAUTH_ISSUER": "https://issuer.example.com/",
    "EDITORIAL_API_BASE": "https://example.com/api",
    "CHEFSIDE_EDITORIAL_READ_TOKEN": "x" * 48,
    "EDITORIAL_OAUTH_CLIENT_ID": "test-client",
    "EDITORIAL_OAUTH_OWNER_SUB": "auth0|test-owner",
}):
    import server


class VerifierTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def claims(self):
        now = int(time.time())
        return dict(iss=server.ISSUER, aud=server.RESOURCE, sub=server.OWNER_SUB,
                    azp=server.CLIENT_ID, iat=now, exp=now + 300,
                    scope=server.SCOPE, permissions=[server.SCOPE])

    async def verify(self, claims, key=None, algorithm="RS256"):
        token = jwt.encode(claims, key or self.key, algorithm=algorithm,
                           headers={"kid": "test"})
        with patch.object(server.JWKS, "get_signing_key_from_jwt",
                          return_value=SimpleNamespace(key=self.key.public_key())):
            return await server.Verifier().verify_token(token)

    async def test_valid(self):
        result = await self.verify(self.claims())
        self.assertIsNotNone(result)
        self.assertEqual(result.client_id, server.CLIENT_ID)
        self.assertIn(server.SCOPE, result.scopes)

    async def test_invalid_claims(self):
        for name, value in [
            ("iss", "https://wrong.example.com/"), ("aud", "wrong"),
            ("sub", "auth0|other"), ("azp", "other"),
            ("exp", int(time.time()) - 60), ("scope", ""),
            ("permissions", []), ("permissions", server.SCOPE),
            ("iat", int(time.time()) + 600),
        ]:
            with self.subTest(claim=name):
                claims = self.claims()
                claims[name] = value
                self.assertIsNone(await self.verify(claims))

    async def test_missing_claims(self):
        for name in ("exp", "iat", "iss", "aud", "sub", "azp", "scope", "permissions"):
            with self.subTest(claim=name):
                claims = self.claims()
                del claims[name]
                self.assertIsNone(await self.verify(claims))

    async def test_wrong_signature(self):
        self.assertIsNone(await self.verify(self.claims(), self.other_key))

    async def test_wrong_algorithm(self):
        self.assertIsNone(await self.verify(self.claims(), "x" * 32, "HS256"))

    async def test_key_lookup_failure(self):
        with patch.object(server.JWKS, "get_signing_key_from_jwt",
                          side_effect=jwt.PyJWKClientError("unavailable")):
            self.assertIsNone(await server.Verifier().verify_token("invalid"))


if __name__ == "__main__":
    unittest.main()
