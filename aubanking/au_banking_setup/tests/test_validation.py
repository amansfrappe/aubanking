import frappe
from frappe.tests import IntegrationTestCase

from aubanking.au_banking_setup.validation import validate_settings


class TestValidation(IntegrationTestCase):
	def test_global_and_child_counts_reject_invalid_values(self):
		for value in ("-1", "1.5", "abc", "\u0661"):
			doc = frappe.get_doc({"doctype": "Banking Settings", "default_max_retry_attempts": value})
			with self.assertRaises(frappe.ValidationError):
				validate_settings(doc)
			doc.default_max_retry_attempts = "0"
			doc.append("retry_rules", {"max_attempts": value})
			with self.assertRaises(frappe.ValidationError):
				validate_settings(doc)

	def test_reversed_window_is_rejected(self):
		doc = frappe.get_doc(
			{"doctype": "Banking Settings", "cutoff_rules": [{"start_time": "18:00", "cutoff_time": "09:00"}]}
		)
		with self.assertRaises(frappe.ValidationError):
			validate_settings(doc)
