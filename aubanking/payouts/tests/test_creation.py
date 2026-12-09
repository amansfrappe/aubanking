import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts.creation import _check_reference, create_payment_order


class TestCreation(IntegrationTestCase):
	def test_reference_pair_is_required(self):
		with self.assertRaises(frappe.ValidationError):
			_check_reference("Journal Entry", None)

	def test_guest_cannot_create_vouchers(self):
		previous = frappe.session.user
		self.addCleanup(frappe.set_user, previous)
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			create_payment_order("company", "bank", [], "Vendor")
