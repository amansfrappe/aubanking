import frappe
from frappe.tests import IntegrationTestCase


class TestPayoutAttempt(IntegrationTestCase):
	def test_parent_persists_reference_and_row_identity(self):
		self.addCleanup(frappe.db.rollback)
		order = frappe.get_doc(
			{"doctype": "Payment Order", "name": "_Test Attempt " + frappe.generate_hash(length=8)}
		)
		order.db_insert()
		order.append("aub_attempts", {"summary_row": "row", "bank_reference": "ref", "status": "Initiated"})
		order.update_children()
		stored = order.reload().aub_attempts[0]
		self.assertEqual(stored.summary_row, "row")
		self.assertEqual(stored.bank_reference, "ref")
		self.assertEqual(stored.status, "Initiated")
