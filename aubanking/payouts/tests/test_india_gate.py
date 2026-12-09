from unittest.mock import patch

from frappe.tests import IntegrationTestCase

from aubanking.api import is_enabled


class TestIndiaGate(IntegrationTestCase):
	def test_country_and_enabled_are_both_required(self):
		for country, enabled, expected in (
			("India", True, True),
			("India", False, False),
			("United States", True, False),
			(None, True, False),
		):
			with self.subTest(country=country, enabled=enabled):
				with (
					patch("frappe.get_cached_value", return_value=country),
					patch("aubanking.api.get", return_value=enabled),
				):
					self.assertIs(is_enabled("_Test Company"), expected)

	def test_missing_company_cannot_enable_banking(self):
		self.assertIs(is_enabled(""), False)
