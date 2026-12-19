import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, random_string


class TestPettyCashEntry(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, frappe.session.user)
		self.addCleanup(frappe.db.rollback)
		suffix = random_string(6)
		self.abbr = suffix[:5].upper()
		self.company = self._company(f"Petty Cash {suffix}", self.abbr, "INR")
		self.other = self._company(f"Other Cash {suffix}", ("X" + suffix)[:5].upper(), "USD")
		self.cash = self._cash(self.company)
		self.expense = self._account("Office Expense", "Expense Account", "Expense")
		self.other_cash = self._cash(self.other)
		self.employee = self._employee(self.company)
		self.other_employee = self._employee(self.other)
		self.maker = self._user("maker", ["Bank Payout Maker"])
		self.reader = self._user("reader", ["Bank Payout Approver"])

	def test_zero_amount_and_the_same_account_are_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self._entry(amount=0).insert()
		with self.assertRaises(frappe.ValidationError):
			self._entry(expense_account=self.cash).insert()

	def test_an_employee_of_another_company_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self._entry(employee=self.other_employee).insert()

	def test_an_account_of_another_company_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self._entry(cash_account=self.other_cash).insert()

	def test_a_non_cash_ledger_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self._entry(cash_account=self.expense).insert()

	def test_submit_posts_cash_out_and_cancel_clears_it(self):
		entry = self._entry(amount=125, remarks="Stationery")
		entry.insert()
		self.assertTrue(entry.name.startswith(f"PCE-{self.abbr}-"))
		entry.submit()
		journal = frappe.get_doc("Journal Entry", entry.journal_entry)
		self.assertEqual(journal.docstatus, 1)
		self.assertEqual(journal.voucher_type, "Cash Entry")
		self.assertEqual(journal.company, self.company)
		self.assertEqual(journal.user_remark, "Stationery")
		lines = {row.account: (flt(row.debit), flt(row.credit)) for row in journal.accounts}
		self.assertEqual(lines[self.expense], (125, 0))
		self.assertEqual(lines[self.cash], (0, 125))
		self.assertEqual(self._active_amount(self.cash), -125)
		self.assertEqual(self._active_amount(self.expense), 125)

		entry.cancel()
		journal.reload()
		self.assertEqual(journal.docstatus, 2)
		self.assertEqual(self._active_amount(self.cash), 0)
		self.assertEqual(self._active_amount(self.expense), 0)

	def test_cash_in_debits_cash(self):
		entry = self._entry(direction="In", amount=40)
		entry.insert()
		entry.submit()
		journal = frappe.get_doc("Journal Entry", entry.journal_entry)
		lines = {row.account: (flt(row.debit), flt(row.credit)) for row in journal.accounts}
		self.assertEqual(lines[self.cash], (40, 0))
		self.assertEqual(lines[self.expense], (0, 40))
		self.assertEqual(self._active_amount(self.cash), 40)

	def test_maker_can_submit_and_approver_cannot(self):
		frappe.set_user(self.maker)
		entry = self._entry(amount=10)
		entry.insert()
		entry.submit()
		self.assertEqual(entry.docstatus, 1)

		frappe.set_user(self.reader)
		blocked = self._entry(amount=15)
		with self.assertRaises(frappe.PermissionError):
			blocked.insert()

	def _company(self, name, abbr, currency):
		company = frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": name,
				"abbr": abbr,
				"default_currency": currency,
				"country": "India",
			}
		)
		company.insert()
		return company.name

	def _cash(self, company):
		return frappe.db.get_value(
			"Account", {"company": company, "account_type": "Cash", "is_group": 0}, "name"
		)

	def _account(self, account_name, account_type, root_type, company=None):
		company = company or self.company
		parent = frappe.db.get_value(
			"Account",
			{
				"company": company,
				"root_type": root_type,
				"is_group": 1,
				"account_type": ("is", "not set"),
			},
			"name",
		)
		account = frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": account_name,
				"company": company,
				"parent_account": parent,
				"account_type": account_type,
				"is_group": 0,
			}
		)
		account.insert()
		return account.name

	def _employee(self, company):
		employee = frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": random_string(6),
				"company": company,
				"gender": "Female",
				"date_of_birth": "1990-05-08",
				"date_of_joining": "2013-01-01",
				"status": "Active",
			}
		)
		employee.insert()
		return employee.name

	def _user(self, label, roles):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"{label}-{random_string(6)}@example.com",
				"first_name": label,
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		)
		user.insert(ignore_permissions=True)
		return user.name

	def _entry(self, **values):
		entry = frappe.new_doc("Petty Cash Entry")
		entry.company = self.company
		entry.employee = self.employee
		entry.posting_date = "2026-12-14"
		entry.direction = "Out"
		entry.cash_account = self.cash
		entry.expense_account = self.expense
		entry.amount = 125
		entry.update(values)
		return entry

	def _active_amount(self, account):
		rows = frappe.get_all(
			"GL Entry",
			filters={"account": account, "is_cancelled": 0},
			fields=["debit", "credit"],
		)
		return flt(sum(flt(row.debit) - flt(row.credit) for row in rows))
