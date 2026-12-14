import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts.sources import require_source


class TestSourceContract(IntegrationTestCase):
	def test_unregistered_purpose_is_refused_before_insert(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Payout Source Refund Request is not registered"):
			require_source("Refund Request")

	def test_document_label_is_not_a_payout_source_link(self):
		self.assertFalse(frappe.db.exists("Payout Source", "Refund RR-1"))
		with self.assertRaisesRegex(frappe.ValidationError, "Payout Source Refund RR-1 is not registered"):
			require_source("Refund RR-1")
