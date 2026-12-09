import frappe
from frappe.tests import IntegrationTestCase

from aubanking.api.accounts import verify


class TestAccountEndpoints(IntegrationTestCase):
	def test_guest_cannot_verify_account(self):
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			verify("missing")
