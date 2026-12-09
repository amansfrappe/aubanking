from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from werkzeug.exceptions import HTTPException, NotFound

from aubanking.pki.pki_validation import PREFIX, serve_auth_file


class TestPKIValidation(IntegrationTestCase):
	def test_public_file_is_served_as_plain_text(self):
		with (
			patch.object(frappe.local, "request", frappe._dict(path=PREFIX + "validation.txt"), create=True),
			patch("frappe.db.get_value", return_value="public-file") as lookup,
			patch("frappe.get_doc") as get_doc,
		):
			get_doc.return_value.get_content.return_value = "domain-validation"
			with self.assertRaises(HTTPException) as result:
				serve_auth_file()
			self.assertEqual(result.exception.response.get_data(as_text=True), "domain-validation")
			self.assertEqual(result.exception.response.mimetype, "text/plain")
			lookup.assert_called_once_with(
				"File", {"file_url": "/files/validation.txt", "is_private": 0}, "name"
			)

	def test_missing_private_and_invalid_paths_are_not_served(self):
		for suffix in ("private.txt", "../validation.txt", "nested/validation.txt", "validation.json"):
			with (
				self.subTest(suffix=suffix),
				patch.object(frappe.local, "request", frappe._dict(path=PREFIX + suffix), create=True),
				patch("frappe.db.get_value", return_value=None),
			):
				self.assertRaises(NotFound, serve_auth_file)
