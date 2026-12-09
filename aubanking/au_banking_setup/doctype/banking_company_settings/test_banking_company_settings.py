import frappe
from frappe.tests import IntegrationTestCase


class TestBankingCompanySettings(IntegrationTestCase):
	def test_company_is_required(self):
		with self.assertRaises(frappe.MandatoryError):
			frappe.get_doc({"doctype": "Banking Company Settings"}).insert()

	def test_override_normalizes_counts_and_rejects_fraction(self):
		doc = frappe.get_doc({"doctype": "Banking Company Settings", "default_max_retry_attempts": " 0009 "})
		doc.validate()
		self.assertEqual(doc.default_max_retry_attempts, "9")
		self.assertEqual(doc.default_retry_delay_minutes, "")
		doc.default_max_retry_attempts = "1.5"
		with self.assertRaises(frappe.ValidationError):
			doc.validate()
