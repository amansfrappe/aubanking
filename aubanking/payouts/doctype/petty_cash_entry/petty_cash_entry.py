import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PettyCashEntry(Document):
	def validate(self):
		if flt(self.amount) <= 0:
			frappe.throw(_("Amount must be greater than zero."))
		if self.cash_account == self.expense_account:
			frappe.throw(_("Cash and expense accounts must differ."))
		employee_company = frappe.db.get_value("Employee", self.employee, "company")
		if employee_company != self.company:
			frappe.throw(_("Employee must belong to the entry Company."))
		for account in (self.cash_account, self.expense_account):
			company = frappe.db.get_value("Account", account, "company")
			if company != self.company:
				frappe.throw(_("Account {0} belongs to another Company.").format(account))

	def on_submit(self):
		out = self.direction == "Out"
		entry = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Cash Entry",
				"company": self.company,
				"posting_date": self.posting_date,
				"user_remark": self.remarks or f"Petty cash {self.name}",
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
		).insert()
		entry.submit()
		self.db_set("journal_entry", entry.name)

	def on_cancel(self):
		if not self.journal_entry:
			return
		entry = frappe.get_doc("Journal Entry", self.journal_entry)
		if entry.docstatus == 1:
			entry.cancel()
