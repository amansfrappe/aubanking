import frappe
from frappe.tests import IntegrationTestCase


class TestPayoutSource(IntegrationTestCase):
	def test_code_names_record_and_is_unique(self):
		self.addCleanup(frappe.db.rollback)
		code = "_Test Source " + frappe.generate_hash(length=8)
		doc = frappe.get_doc({"doctype": "Payout Source", "source_code": code}).insert()
		self.assertEqual(doc.name, code)
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc({"doctype": "Payout Source", "source_code": code}).insert()

	def test_guest_cannot_create_source(self):
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "Payout Source", "source_code": "Unauthorized"}).insert()
