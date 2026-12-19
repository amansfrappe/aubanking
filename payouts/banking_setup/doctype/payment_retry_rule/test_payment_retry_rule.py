import frappe
from frappe.tests import IntegrationTestCase


class TestPaymentRetryRule(IntegrationTestCase):
	def test_parent_preserves_retry_policy(self):
		self.addCleanup(frappe.db.rollback)
		doc = frappe.get_single("Banking Settings")
		doc.set("retry_rules", [])
		doc.append("retry_rules", {"max_attempts": 4, "retry_after_minutes": 90, "retry_on_bank_failure": 1})
		doc.save()
		row = doc.reload().retry_rules[0]
		self.assertEqual(row.max_attempts, "4")
		self.assertEqual(row.retry_after_minutes, "90")
		self.assertEqual(row.retry_on_bank_failure, 1)
