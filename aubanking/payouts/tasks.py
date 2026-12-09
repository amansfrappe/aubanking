import frappe
from frappe.utils import get_datetime, now_datetime

from aubanking.api import is_enabled
from aubanking.payouts import attempts, service


def dispatch_queued():
	_enqueue("Queued", "aub_next_open_at")


def submit_due_retries():
	_enqueue("Retry Scheduled", "aub_next_retry_at")


def _enqueue(status, field):
	for name in frappe.get_all(
		"Payment Order",
		filters={"docstatus": 1, "aub_banking_status": status, field: ["<=", now_datetime()]},
		pluck="name",
	):
		frappe.enqueue(
			"aubanking.payouts.tasks.dispatch",
			payment_order=name,
			queue="long",
			job_id=f"aub:{name}",
			deduplicate=True,
		)


def dispatch(payment_order):
	order = frappe.get_doc("Payment Order", payment_order, for_update=True)
	if order.docstatus != 1 or not is_enabled(order.company) or not order.aub_released_by:
		return
	status = order.aub_banking_status
	field = "aub_next_open_at" if status == "Queued" else "aub_next_retry_at"
	if (
		status not in ("Queued", "Retry Scheduled")
		or not order.get(field)
		or get_datetime(order.get(field)) > now_datetime()
	):
		return
	original = frappe.session.user
	try:
		frappe.set_user(order.aub_released_by)
		if status == "Queued":
			return service.release_payout(order.name, transfer_mode=order.aub_transfer_mode)
		rows = []
		for row in order.summary:
			attempt = attempts.latest(order, row)
			result = attempts.decision(
				order, row, (attempt.failure_kind if attempt else None) or "Bank Failure"
			)
			if result.allowed and result.next_retry_at <= now_datetime():
				rows.append(row.name)
		if rows:
			return service.retry_payout(order.name, rows=rows)
	finally:
		frappe.set_user(original)
