"""Exact, Company/account-scoped payout matching; ERPNext owns allocation."""

import frappe

from aubanking.api import is_enabled


def after_insert(doc, method=None):
	company = frappe.db.get_value("Bank Account", doc.bank_account, "company")
	if not is_enabled(company):
		return
	link_payout(doc, company)
	from aubanking.statements.settlement import on_statement

	on_statement(doc)
	for handler in frappe.get_hooks("aubanking_bank_transaction_created"):
		frappe.get_attr(handler)(doc)


def link_payout(doc, company):
	if not doc.reference_number or not doc.withdrawal or doc.deposit or doc.payment_entries:
		return
	matches = frappe.db.sql(
		"""select s.name, s.payment_entry from `tabPayment Order Summary` s
		inner join `tabPayment Order` p on p.name = s.parent
		where BINARY s.reference_number = BINARY %s and p.company = %s
		and p.company_bank_account = %s and p.docstatus = 1
		and s.parenttype = 'Payment Order' limit 2""",
		(doc.reference_number, company, doc.bank_account),
		as_dict=True,
	)
	if len(matches) > 1:
		frappe.log_error(
			title="Ambiguous payout UTR",
			message=f"Bank Transaction {doc.name}: multiple payout rows match the exact reference; reconcile manually.",
		)
		return
	if not matches or not matches[0].payment_entry:
		return
	payment = frappe.db.get_value(
		"Payment Entry",
		matches[0].payment_entry,
		["company", "docstatus", "payment_type"],
		as_dict=True,
		for_update=True,
	)
	if not payment or payment.company != company or payment.docstatus != 1 or payment.payment_type != "Pay":
		return
	doc.add_payment_entries([{"payment_doctype": "Payment Entry", "payment_name": matches[0].payment_entry}])
	if doc.docstatus == 0:
		doc.allocate_payment_entries()
	doc.save(ignore_permissions=True)
