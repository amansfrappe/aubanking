from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.statements import settlement


class TestSettlement(IntegrationTestCase):
	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		self.suffix = frappe.generate_hash(length=8)
		self.company = "_Test Settlement " + self.suffix
		self.other = self.company + " Other"
		self.bank = "_Test Bank " + self.suffix
		self.utr = "_Test UTR " + self.suffix
		self.order = frappe.get_doc(
			{
				"doctype": "Payment Order",
				"name": "_Test Order " + self.suffix,
				"company": self.company,
				"company_bank_account": self.bank,
				"docstatus": 1,
			}
		)
		self.order.db_insert()
		self.payment = frappe.get_doc(
			{
				"doctype": "Payment Entry",
				"name": "_Test Payment " + self.suffix,
				"company": self.company,
				"payment_type": "Pay",
				"docstatus": 1,
				"status": "Submitted",
			}
		)
		self.payment.db_insert()
		self.row = self.order.append(
			"summary",
			{"reference_number": self.utr, "payment_entry": self.payment.name, "payment_status": "Processed"},
		)
		self.row.db_insert()
		self.enabled = patch("aubanking.api.is_enabled", return_value=True)
		self.enabled.start()
		self.addCleanup(self.enabled.stop)

	def statement(self, *, reference=None, company=None, deposit=0, withdrawal=10):
		return frappe._dict(
			name="BT-" + self.suffix,
			company=company or self.company,
			bank_account=self.bank,
			reference_number=self.utr if reference is None else reference,
			deposit=deposit,
			withdrawal=withdrawal,
			status="Pending",
			docstatus=0,
			payment_entries=[],
		)

	def test_receipt_marks_the_matching_attempt_settled(self):
		doc = self.statement()
		self.assertEqual(settlement.apply(doc), "settled")
		self.assertEqual(settlement.apply(doc), "settled")
		self.assertEqual(
			frappe.db.get_value("Payment Order Summary", self.row.name, "payment_status"), "Processed"
		)
		self.assertEqual(self.payment.reload().status, "Reconciled")

	def test_failed_reference_records_failure_without_allocating(self):
		self.row.db_set("payment_status", "Failed")
		doc = self.statement()
		self.assertEqual(settlement.apply(doc), "failed")
		self.assertEqual(settlement.apply(doc), "failed")
		self.assertFalse(doc.payment_entries)
		self.assertEqual(self.payment.reload().status, "Submitted")

	def test_reversal_credit_marks_the_paid_row_reversed(self):
		doc = self.statement(deposit=10, withdrawal=0)
		self.assertEqual(settlement.apply(doc), "reversed")
		self.assertEqual(settlement.apply(doc), "reversed")
		self.assertEqual(
			frappe.db.get_value("Payment Order Summary", self.row.name, "payment_status"), "Failed"
		)
		self.assertEqual(self.payment.reload().status, "Cancelled")

	def test_other_company_and_fuzzy_reference_are_ignored(self):
		self.assertIsNone(settlement.apply(self.statement(company=self.other)))
		self.assertIsNone(settlement.apply(self.statement(reference=self.utr.lower())))
		self.assertEqual(
			frappe.db.get_value("Payment Order Summary", self.row.name, "payment_status"), "Processed"
		)
		self.assertEqual(self.payment.reload().status, "Submitted")
