import os
from unittest.mock import patch
from django.test import TestCase
from .models import Resource

TOKEN = "test-token-" + "x" * 40
URL = "/api/editorial/v1/projects/"


class EditorialAPITests(TestCase):
    def test_disabled(self):
        with patch.dict(os.environ, {"CHEFSIDE_EDITORIAL_READ_TOKEN": ""}):
            self.assertEqual(self.client.get(URL).status_code, 401)

    def test_authenticated_read(self):
        Resource.objects.create(title="Chefside", url="https://chefside.fr")
        with patch.dict(os.environ, {"CHEFSIDE_EDITORIAL_READ_TOKEN": TOKEN}):
            self.assertEqual(self.client.get(URL).status_code, 401)
            self.assertEqual(self.client.get(URL, HTTP_AUTHORIZATION="Bearer wrong").status_code, 401)
            response = self.client.get(URL, HTTP_AUTHORIZATION="Bearer " + TOKEN)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["items"][0]["title"], "Chefside")
            self.assertEqual(response["Cache-Control"], "no-store")
            self.assertEqual(self.client.post(URL, HTTP_AUTHORIZATION="Bearer " + TOKEN).status_code, 405)

    def test_all_endpoints_require_token_and_reject_writes(self):
        urls = ["/api/editorial/v1/posts/", "/api/editorial/v1/posts/999999/",
                "/api/editorial/v1/projects/", "/api/editorial/v1/pages/"]
        with patch.dict(os.environ, {"CHEFSIDE_EDITORIAL_READ_TOKEN": TOKEN}):
            for url in urls:
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 401)
                    self.assertEqual(self.client.get(url, HTTP_AUTHORIZATION="Bearer wrong").status_code, 401)
                    for method in ("post", "put", "patch", "delete"):
                        self.assertEqual(getattr(self.client, method)(
                            url, HTTP_AUTHORIZATION="Bearer " + TOKEN).status_code, 405)
                    response = self.client.get(url, HTTP_AUTHORIZATION="Bearer " + TOKEN)
                    self.assertEqual(response.status_code, 404 if "999999" in url else 200)
                    self.assertEqual(response["Cache-Control"], "no-store")
                    self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")

    def test_short_configured_token_is_rejected(self):
        with patch.dict(os.environ, {"CHEFSIDE_EDITORIAL_READ_TOKEN": "short"}):
            self.assertEqual(self.client.get(URL, HTTP_AUTHORIZATION="Bearer short").status_code, 401)
