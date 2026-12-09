import frappe
from frappe.tests import IntegrationTestCase

from aubanking.api.payouts import create_from_bank_entry


class TestPayoutEndpoints(IntegrationTestCase):
	def test_guest_cannot_create_from_bank_entry(self):
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			create_from_bank_entry("missing")
