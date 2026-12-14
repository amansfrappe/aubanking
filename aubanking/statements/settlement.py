"""Match one Company bank statement line to a payout row.

A withdrawal with the exact UTR settles a Processed row and reconciles its
Payment Entry. The same reference on a Failed or Rejected row records the
failure and leaves the voucher alone. A later credit reverses a settled row through the same cancel path a failed
payout uses, then notifies the registered producer once. Running the same line
again returns the same outcome.
"""

import frappe
from frappe import _

from aubanking import api
from aubanking.payouts.payment_order import emit_status_changes

SETTLED = "settled"
FAILED = "failed"
REVERSED = "reversed"


def apply(doc):
	company = doc.get("company") or frappe.db.get_value("Bank Account", doc.bank_account, "company")
	if not api.is_enabled(company) or not doc.reference_number or (doc.deposit and doc.withdrawal):
		return None
	matches = _rows(doc.reference_number, company, doc.bank_account)
	if len(matches) != 1:
		if len(matches) > 1:
			frappe.log_error(
				title="Ambiguous payout receipt",
				message=_("Bank Transaction {0} matches more than one payout row.").format(doc.name),
			)
		return None
	row = matches[0]
	if doc.withdrawal and not doc.deposit:
		return _receipt(doc, row, company)
	if doc.deposit and not doc.withdrawal:
		return _reversal(doc, row, company)
	return None


def _rows(reference, company, bank_account):
	return frappe.db.sql(
		"""select s.name, s.parent, s.payment_entry, s.payment_status
		from `tabPayment Order Summary` s
		inner join `tabPayment Order` p on p.name = s.parent
		where BINARY s.reference_number = BINARY %s and p.company = %s
		and p.company_bank_account = %s and p.docstatus = 1
		and s.parenttype = 'Payment Order' limit 2""",
		(reference, company, bank_account),
		as_dict=True,
	)


def _receipt(doc, row, company):
	if row.payment_status in ("Failed", "Rejected"):
		return FAILED
	if row.payment_status != "Processed":
		return None
	payment = _payment(row.payment_entry, company)
	if payment and payment.status == "Submitted":
		frappe.db.set_value("Payment Entry", row.payment_entry, "status", "Reconciled")
	_allocate(doc, row.payment_entry)
	return SETTLED


def _reversal(doc, row, company):
	if row.payment_status not in ("Processed", "Failed"):
		return None
	if row.payment_status != "Processed":
		return REVERSED
	order = frappe.get_doc("Payment Order", row.parent)
	old = {item.name: item.payment_status for item in order.summary}
	frappe.db.set_value("Payment Order Summary", row.name, "payment_status", "Failed")
	if _payment(row.payment_entry, company):
		payment = frappe.get_doc("Payment Entry", row.payment_entry)
		payment.flags.from_bank_failure = True
		try:
			payment.cancel()
		finally:
			payment.flags.pop("from_bank_failure", None)
	order.reload()
	emit_status_changes(order, old)
	return REVERSED


def _allocate(doc, payment_entry):
	if doc.doctype != "Bank Transaction" or doc.payment_entries:
		return
	doc.add_payment_entries([{"payment_doctype": "Payment Entry", "payment_name": payment_entry}])
	if doc.docstatus == 0:
		doc.allocate_payment_entries()
	doc.save(ignore_permissions=True)


def _payment(name, company):
	payment = frappe.db.get_value(
		"Payment Entry",
		name,
		["company", "docstatus", "payment_type", "status"],
		as_dict=True,
	)
	if payment and payment.company == company and payment.docstatus == 1 and payment.payment_type == "Pay":
		return payment
	return None


def on_statement(doc, method=None):
	company = doc.get("company") or frappe.db.get_value("Bank Account", doc.bank_account, "company")
	if api.is_enabled(company):
		apply(doc)
