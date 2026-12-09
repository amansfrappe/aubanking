import frappe
from frappe.tests import IntegrationTestCase

from aubanking.connector_extensions.install import setup_custom_fields


class TestInstall(IntegrationTestCase):
	def test_credentials_are_password_fields_and_status_is_read_only(self):
		setup_custom_fields()
		setup_custom_fields()
		self.assertEqual(
			frappe.db.count("Custom Field", {"dt": "ICICI Connector", "fieldname": "btb_api_secret"}), 1
		)
		self.assertEqual(frappe.get_meta("ICICI Connector").get_field("btb_api_secret").fieldtype, "Password")
		self.assertEqual(frappe.get_meta("Payment Order").get_field("aub_banking_status").read_only, 1)
