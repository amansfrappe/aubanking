from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.statements import settlement


class _Producer:
	def __init__(self):
		self.calls = []

	def on_status(self, payment_order, row_id, old, new):
		self.calls.append((payment_order, row_id, old, new))


class _Voucher:
	def __init__(self, payment):
		self.payment = payment
		self.cancels = 0
		self.docstatus = payment.docstatus
		self.flags = frappe._dict()

	def cancel(self):
		self.cancels += 1
		self.saw_bank_failure = bool(self.flags.from_bank_failure)
		self.payment.db_set({"docstatus": 2, "status": "Cancelled"})
		self.docstatus = 2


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

	def test_reversal_credit_cancels_the_voucher_and_notifies_once(self):
		self.order.db_set("aub_payout_source", "Refund")
		self.order.summary = [frappe._dict(name=self.row.name, payment_status="Processed")]
		self.order.reload = lambda: self.order.summary.__setitem__(
			0, frappe._dict(name=self.row.name, payment_status="Failed")
		)
		self.voucher = _Voucher(self.payment)
		producer = _Producer()
		hooks = frappe.get_hooks
		attrs = frappe.get_attr
		doc = self.statement(deposit=10, withdrawal=0)
		with (
			patch(
				"frappe.get_hooks",
				side_effect=lambda name=None, *args, **kwargs: {"Refund": ["test.producer"]}
				if name == "aubanking_payout_sources"
				else hooks(name, *args, **kwargs),
			),
			patch(
				"frappe.get_attr",
				side_effect=lambda path: (lambda: producer) if path == "test.producer" else attrs(path),
			),
			patch("frappe.get_doc", side_effect=self._loaded),
		):
			self.assertEqual(settlement.apply(doc), "reversed")
			self.assertEqual(settlement.apply(doc), "reversed")
		self.assertEqual(
			frappe.db.get_value("Payment Order Summary", self.row.name, "payment_status"), "Failed"
		)
		self.assertEqual(self.voucher.cancels, 1)
		self.assertTrue(self.voucher.saw_bank_failure)
		self.assertEqual(self.payment.reload().docstatus, 2)
		self.assertEqual(self.payment.status, "Cancelled")
		self.assertEqual(producer.calls, [(self.order.name, self.row.name, "Processed", "Failed")])

	def _loaded(self, *args, **kwargs):
		if args[:2] == ("Payment Entry", self.payment.name):
			return self.voucher
		if args[:2] == ("Payment Order", self.order.name):
			return self.order
		return frappe.get_doc(*args, **kwargs)

	def test_other_company_and_fuzzy_reference_are_ignored(self):
		self.assertIsNone(settlement.apply(self.statement(company=self.other)))
		self.assertIsNone(settlement.apply(self.statement(reference=self.utr.lower())))
		self.assertEqual(
			frappe.db.get_value("Payment Order Summary", self.row.name, "payment_status"), "Processed"
		)
		self.assertEqual(self.payment.reload().status, "Submitted")
