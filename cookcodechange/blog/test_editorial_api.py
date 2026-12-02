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
