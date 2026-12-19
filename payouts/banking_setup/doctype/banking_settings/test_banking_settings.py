import frappe
from frappe.tests import IntegrationTestCase


class TestBankingSettings(IntegrationTestCase):
	def test_explicit_zero_defaults_survive_save(self):
		self.addCleanup(frappe.db.rollback)
		doc = frappe.get_single("Banking Settings")
		doc.update({"default_max_retry_attempts": 0, "maker_checker": 0})
		doc.save()
		doc.reload()
		self.assertEqual(doc.default_max_retry_attempts, "0")
		self.assertEqual(doc.maker_checker, 0)

	def test_guest_cannot_change_global_policy(self):
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			frappe.get_single("Banking Settings").save()
