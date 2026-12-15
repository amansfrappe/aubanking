import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate


class PettyCashEntry(Document):
	def before_insert(self):
		self.company_abbr = frappe.db.get_value("Company", self.company, "abbr")

	def validate(self):
		if flt(self.amount) <= 0:
			frappe.throw(_("Amount must be greater than zero."))
		if self.cash_account == self.expense_account:
			frappe.throw(_("Cash and expense accounts must differ."))
		self._require_company_match("Employee", self.employee, "company")
		self._require_cash_account()
		self._require_company_match("Account", self.expense_account, "company")

	def on_submit(self):
		entry = self._journal()
		entry.flags.ignore_permissions = True
		entry.insert(ignore_permissions=True)
		entry.submit()
		self.db_set("journal_entry", entry.name)

	def on_cancel(self):
		if not self.journal_entry:
			return
		entry = frappe.get_doc("Journal Entry", self.journal_entry)
		if entry.docstatus == 1:
			entry.cancel()

	def _require_company_match(self, doctype, name, fieldname):
		company = frappe.db.get_value(doctype, name, fieldname)
		if company != self.company:
			frappe.throw(_("{0} {1} belongs to another Company.").format(doctype, name))

	def _require_cash_account(self):
		company, account_type, is_group = frappe.db.get_value(
			"Account", self.cash_account, ("company", "account_type", "is_group")
		)
		if company != self.company:
			frappe.throw(_("Account {0} belongs to another Company.").format(self.cash_account))
		if account_type != "Cash" or is_group:
			frappe.throw(_("Cash Account must be a ledger of type Cash."))

	def _journal(self):
		out = self.direction == "Out"
		return frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Cash Entry",
				"company": self.company,
				"posting_date": getdate(self.posting_date),
				"user_remark": self.remarks or _("Petty cash {0}").format(self.name),
				"accounts": [
					{
						"account": self.expense_account if out else self.cash_account,
						"debit_in_account_currency": self.amount,
					},
					{
						"account": self.cash_account if out else self.expense_account,
						"credit_in_account_currency": self.amount,
					},
				],
			}
		)
