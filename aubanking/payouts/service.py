"""Permission-checked entry points to the fork's payment flow."""

import frappe
from frappe import _
from frappe.utils import now_datetime
from india_banking.india_banking.doctype.india_banking_connector import india_banking_connector as fork

from aubanking.au_banking_setup.settings import get
from aubanking.payouts import attempts
from aubanking.payouts.payment_order import check_company, check_release, emit_status_changes, require_role


def _order(name):
	order = frappe.get_doc("Payment Order", name, for_update=True)
	order.check_permission("write")
	check_company(order.company)
	if order.docstatus != 1:
		frappe.throw(_("A submitted Payment Order is required."))
	return order


def _result(order, result):
	order.reload()
	return {
		"payment_order": order.name,
		"banking_status": order.aub_banking_status,
		**(result if isinstance(result, dict) else {}),
	}


def release_payout(payment_order: str, *, transfer_mode: str, otp: str | None = None) -> dict:
	order = _order(payment_order)
	check_release(order)
	if transfer_mode not in ("Single", "Bulk"):
		frappe.throw(_("Transfer mode must be Single or Bulk."))
	if (
		order.aub_transfer_mode
		and order.aub_transfer_mode != transfer_mode
		and any(row.payment_initiated for row in order.summary)
	):
		frappe.throw(_("The transfer mode cannot change after a bank initiation."))
	if not any(row.payment_status == "Pending" and not row.payment_initiated for row in order.summary):
		frappe.throw(_("There are no uninitiated pending payments to release."))
	order.db_set("aub_transfer_mode", transfer_mode, update_modified=False)
	return _result(order, fork.make_payment(order.name, otp=otp))


def refresh_payout_status(payment_order: str) -> dict:
	order = _order(payment_order)
	require_role("Bank Payout Maker", get(order.company, "release_role", "Bank Payout Approver"))
	return _result(order, fork.get_payment_status(order.name))


def retry_payout(payment_order: str, rows: list[str] | None = None, reason: str | None = None) -> dict:
	order = _order(payment_order)
	check_release(order)
	selected = (
		set(rows)
		if rows is not None
		else {row.name for row in order.summary if row.payment_status in ("Failed", "Rejected")}
	)
	by_name = {row.name: row for row in order.summary}
	if not selected or not selected <= by_name.keys():
		frappe.throw(_("Select failed rows belonging to this Payment Order."))
	for name in selected:
		row = by_name[name]
		if row.payment_status not in ("Failed", "Rejected"):
			frappe.throw(
				_(
					"Only bank-confirmed Failed or Rejected rows may be retried. Refresh unresolved payments first."
				)
			)
		if row.payment_entry and frappe.db.get_value("Payment Entry", row.payment_entry, "docstatus") == 2:
			frappe.throw(
				_("The fork cancelled this row's Payment Entry. Restore its accounting before retrying.")
			)
		decision = attempts.decision(order, row)
		if not decision.allowed:
			frappe.throw(_("The retry attempt limit has been reached."))
		if decision.next_retry_at > now_datetime():
			frappe.throw(_("The configured retry delay has not elapsed."))
	old = {row.name: row.payment_status for row in order.summary}
	for name in selected:
		by_name[name].db_set(
			{
				"payment_status": "Pending",
				"payment_initiated": 0,
				"payment_date": None,
				"reference_number": None,
				"message": None,
				"aub_retry_pending": 1,
			},
			update_modified=False,
		)
	emit_status_changes(order, old)
	if reason:
		order.add_comment("Comment", frappe.utils.escape_html(reason))
	return _result(order, fork.make_payment(order.name))
