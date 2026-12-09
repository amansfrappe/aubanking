"""Attempt references and retry decisions; unresolved bank outcomes are never resent."""

from datetime import timedelta

import frappe
from frappe.utils import get_datetime, now_datetime

from aubanking.au_banking_setup.settings import get
from aubanking.payouts.window import matching_rule

FAILURE_FIELDS = {
	"Timeout": "retry_on_timeout",
	"Connection Error": "retry_on_connection_error",
	"Bank Failure": "retry_on_bank_failure",
}


def latest(order, row):
	return next(
		(attempt for attempt in reversed(order.get("aub_attempts") or []) if attempt.summary_row == row.name),
		None,
	)


def policy(order, row):
	bank = order.get("company_bank") or frappe.db.get_value(
		"Bank Account", order.company_bank_account, "bank"
	)
	rule = matching_rule(order.company, "retry_rules", bank, row.mode_of_transfer)
	return frappe._dict(
		rule_name=rule.get("name") if rule else "Company defaults",
		max_attempts=int(
			rule.get("max_attempts")
			if rule and rule.get("max_attempts") not in (None, "")
			else get(order.company, "default_max_retry_attempts", 3)
		),
		delay=int(
			rule.get("retry_after_minutes")
			if rule and rule.get("retry_after_minutes") not in (None, "")
			else get(order.company, "default_retry_delay_minutes", 15)
		),
		**{
			flag: bool(rule.get(flag)) if rule else kind != "Bank Failure"
			for kind, flag in FAILURE_FIELDS.items()
		},
	)


def decision(order, row, failure=None, at=None):
	rule = policy(order, row)
	attempt = latest(order, row)
	retries = sum(
		1 for item in order.get("aub_attempts") or [] if item.summary_row == row.name and item.is_retry
	)
	allowed = row.payment_status in ("Failed", "Rejected") and retries < rule.max_attempts
	if failure is not None:
		allowed = allowed and bool(rule.get(FAILURE_FIELDS.get(failure, "")))
	due = (
		get_datetime(attempt.completed_at or attempt.started_at) + timedelta(minutes=rule.delay)
		if attempt
		else (at or now_datetime())
	)
	return frappe._dict(
		allowed=allowed,
		next_retry_at=due if allowed else None,
		attempts_used=retries,
		max_attempts=rule.max_attempts,
	)


def is_retry_allowed(payment_order, failure=None):
	order = (
		frappe.get_doc("Payment Order", payment_order) if isinstance(payment_order, str) else payment_order
	)
	results = [
		decision(order, row, failure) for row in order.summary if row.payment_status in ("Failed", "Rejected")
	]
	return frappe._dict(allowed=bool(results) and all(result.allowed for result in results), rows=results)


def begin(order, rows):
	batch = frappe.generate_hash(length=10)
	for row in rows:
		previous = latest(order, row)
		if previous and previous.status not in ("Failed", "Rejected"):
			continue
		attempt = order.append(
			"aub_attempts",
			{
				"summary_row": row.name,
				"bank_reference": frappe.generate_hash(length=10),
				"batch_reference": batch,
				"started_at": now_datetime(),
				"status": "Pending",
				"is_retry": int(previous is not None or bool(row.get("aub_retry_pending"))),
				"retry_rule": policy(order, row).rule_name,
			},
		)
		attempt.db_insert()
		row.db_set("aub_retry_pending", 0, update_modified=False)


def record_results(order):
	due = []
	for row in order.summary:
		attempt = latest(order, row)
		if not attempt:
			continue
		if attempt.status != row.payment_status:
			values = {"status": row.payment_status}
			if row.payment_status in ("Processed", "Failed", "Rejected"):
				values["completed_at"] = now_datetime()
			attempt.db_set(values, update_modified=False)
		if row.payment_status in ("Failed", "Rejected"):
			result = decision(order, row, attempt.failure_kind or "Bank Failure")
			if result.allowed:
				due.append(result.next_retry_at)
	order.db_set("aub_next_retry_at", min(due) if due else None, update_modified=False)
	if due and order.get("aub_banking_status") != "Queued":
		order.db_set("aub_banking_status", "Retry Scheduled", update_modified=False)


def unresolved(order, rows, failure):
	for row in rows:
		attempt = latest(order, row)
		if attempt:
			attempt.db_set("failure_kind", failure, update_modified=False)
		row.db_set({"payment_initiated": 1, "payment_status": "Pending"}, update_modified=False)
	return {"unresolved": True, "reason": failure}


def map_response(order, details):
	"""Only the current reference can mutate a row; old-attempt replies disappear."""
	if "summary_details" not in details:
		return details
	active = {
		attempt.bank_reference: row.name
		for row in order.summary
		if (attempt := latest(order, row))
		and attempt.status not in ("Processed", "Failed", "Rejected")
		and row.payment_status not in ("Processed", "Failed", "Rejected")
	}
	untracked = {row.name for row in order.summary if latest(order, row) is None}
	mapped = {}
	for reference, value in details.summary_details.items():
		if reference in active:
			mapped[active[reference]] = value
		elif reference in untracked:
			mapped[reference] = value
	return frappe._dict({**details, "summary_details": mapped})
