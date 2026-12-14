from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts.doctype.petty_cash_entry.petty_cash_entry import PettyCashEntry


def entry(**values):
	doc = frappe.new_doc("Petty Cash Entry")
	doc.company = "_Test Company"
	doc.employee = "EMP-1"
	doc.posting_date = "2026-12-14"
	doc.direction = "Out"
	doc.cash_account = "Cash - TC"
	doc.expense_account = "Expense - TC"
	doc.amount = 125
	for key, value in values.items():
		setattr(doc, key, value)
	return doc


class TestPettyCashEntry(IntegrationTestCase):
	def test_zero_amount_and_the_same_account_are_rejected(self):
		with patch.object(frappe.db, "get_value", return_value="_Test Company"):
			with self.assertRaises(frappe.ValidationError):
				entry(amount=0).validate()
			with self.assertRaises(frappe.ValidationError):
				entry(expense_account="Cash - TC").validate()

	def test_an_employee_of_another_company_is_rejected(self):
		with patch.object(
			frappe.db, "get_value", side_effect=["Other Company", "_Test Company", "_Test Company"]
		):
			with self.assertRaises(frappe.ValidationError):
				entry().validate()

	def test_submit_posts_a_cash_journal_and_stores_it(self):
		doc = entry()
		doc.name = "PCE-2026-00001"
		journal = Mock()
		journal.name = "JV-1"
		with patch.object(frappe, "get_doc", return_value=journal), patch.object(doc, "db_set") as db_set:
			PettyCashEntry.on_submit(doc)
		journal.insert.assert_called_once()
		journal.submit.assert_called_once()
		self.assertEqual(journal.insert.return_value, None)
		accounts = frappe.get_doc.call_args.args[0]["accounts"]
		self.assertEqual(accounts[0]["account"], "Expense - TC")
		self.assertEqual(accounts[1]["account"], "Cash - TC")
		self.assertEqual(db_set.call_args.args, ("journal_entry", "JV-1"))
