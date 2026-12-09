from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.statements import bank_transaction


class TestBankTransaction(IntegrationTestCase):
	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		self.suffix = frappe.generate_hash(length=8)
		self.company = "_Test Statement " + self.suffix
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
			}
		)
		self.payment.db_insert()
		row = self.order.append(
			"summary",
			{"reference_number": self.utr, "payment_entry": self.payment.name, "payment_status": "Processed"},
		)
		row.db_insert()
		self.doc = frappe._dict(
			name="transaction",
			bank_account=self.bank,
			reference_number=self.utr,
			withdrawal=10,
			deposit=0,
			payment_entries=[],
			docstatus=0,
			add_payment_entries=Mock(),
			allocate_payment_entries=Mock(),
			save=Mock(),
		)

	def test_exact_utr_links_submitted_payment(self):
		bank_transaction.link_payout(self.doc, self.company)
		self.doc.add_payment_entries.assert_called_once_with(
			[{"payment_doctype": "Payment Entry", "payment_name": self.payment.name}]
		)
		self.doc.allocate_payment_entries.assert_called_once()

	def test_ambiguous_reference_is_logged_and_not_linked(self):
		row = self.order.append("summary", {"reference_number": self.utr, "payment_entry": self.payment.name})
		row.db_insert()
		with patch("frappe.log_error") as log:
			bank_transaction.link_payout(self.doc, self.company)
			log.assert_called_once()
		self.doc.add_payment_entries.assert_not_called()

	def test_fuzzy_or_other_company_reference_is_not_linked(self):
		self.doc.reference_number = self.utr + " extra"
		bank_transaction.link_payout(self.doc, self.company)
		self.doc.reference_number = self.utr.lower()
		bank_transaction.link_payout(self.doc, self.company)
		self.doc.reference_number = self.utr
		bank_transaction.link_payout(self.doc, self.company + " Other")
		self.doc.add_payment_entries.assert_not_called()

	def test_existing_allocation_and_draft_voucher_are_not_changed(self):
		self.payment.db_set("docstatus", 0)
		bank_transaction.link_payout(self.doc, self.company)
		self.payment.db_set("docstatus", 1)
		self.doc.payment_entries = [frappe._dict(payment_entry="manual")]
		bank_transaction.link_payout(self.doc, self.company)
		self.doc.add_payment_entries.assert_not_called()

	def test_optional_fee_consumer_receives_created_statement(self):
		consumer = Mock()
		with (
			patch.object(bank_transaction, "is_enabled", return_value=True),
			patch.object(bank_transaction, "link_payout"),
			patch("frappe.db.get_value", return_value=self.company),
			patch("frappe.get_hooks", return_value=["test.fee_statement"]),
			patch("frappe.get_attr", return_value=consumer),
		):
			bank_transaction.after_insert(self.doc)
		consumer.assert_called_once_with(self.doc)

	def test_disabled_company_emits_nothing(self):
		with (
			patch.object(bank_transaction, "is_enabled", return_value=False),
			patch("frappe.db.get_value", return_value=self.company),
			patch("frappe.get_hooks") as hooks,
		):
			bank_transaction.after_insert(self.doc)
		hooks.assert_not_called()

	def test_inserted_statement_persists_real_allocation_and_clearance(self):
		account = "_Test Ledger " + self.suffix
		frappe.get_doc(
			{
				"doctype": "Company",
				"name": self.company,
				"company_name": self.company,
				"country": "India",
				"default_currency": "INR",
				"abbr": self.suffix,
			}
		).db_insert()
		frappe.get_doc(
			{
				"doctype": "Account",
				"name": account,
				"account_name": account,
				"company": self.company,
				"account_type": "Bank",
				"account_currency": "INR",
			}
		).db_insert()
		frappe.get_doc(
			{
				"doctype": "Bank Account",
				"name": self.bank,
				"account_name": self.bank,
				"account": account,
				"company": self.company,
				"is_company_account": 1,
			}
		).db_insert()
		frappe.get_doc(
			{"doctype": "Banking Company Settings", "company": self.company, "enabled": "Yes"}
		).insert()
		frappe.get_doc(
			{
				"doctype": "GL Entry",
				"name": "_Test GL " + self.suffix,
				"account": account,
				"company": self.company,
				"voucher_type": "Payment Entry",
				"voucher_no": self.payment.name,
				"credit_in_account_currency": 10,
				"credit": 10,
				"posting_date": "2026-01-01",
			}
		).db_insert()
		doc = frappe.get_doc(
			{
				"doctype": "Bank Transaction",
				"date": "2026-01-02",
				"bank_account": self.bank,
				"withdrawal": 10,
				"currency": "INR",
				"reference_number": self.utr,
			}
		).insert()
		doc.reload()
		self.assertEqual(doc.payment_entries[0].payment_entry, self.payment.name)
		self.assertEqual(doc.allocated_amount, 10)
		self.assertEqual(doc.unallocated_amount, 0)
		self.assertEqual(str(self.payment.reload().clearance_date), "2026-01-02")
