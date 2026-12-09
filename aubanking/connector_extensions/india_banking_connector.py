"""Company-scoped guards around the dependency's request and status flow."""

from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.utils import get_time, now_datetime

from aubanking.api import is_enabled
from aubanking.au_banking_setup.settings import get
from aubanking.payouts.payment_order import check_release, emit_status_changes


def blocked_rule(company, bank, mode, at=None):
	"""Return the blocking rule; blank transfer mode is the all-modes rule."""
	if not get(company, "validate_cutoff", True):
		return None
	rules = [
		r for r in get(company, "cutoff_rules", ()) if r.get("enabled") and r.get("bank") in (None, "", bank)
	]
	rule = next((r for r in rules if r.get("transfer_mode") == mode), None)
	if rule is None:
		rule = next((r for r in rules if r.get("transfer_mode") in (None, "", "All")), None)
	if rule is None:
		return None
	zone = ZoneInfo(get(company, "banking_timezone") or "UTC")
	current = at.astimezone(zone) if at else datetime.now(zone)
	clock = current.time().replace(tzinfo=None)
	start, end = rule.get("start_time"), rule.get("cutoff_time")
	if (start and clock < get_time(start)) or (end and clock > get_time(end)):
		return rule
	holiday_list = rule.get("holiday_list") or get(company, "bank_holiday_list")
	if holiday_list and not (
		rule.get("allow_holiday_payment") or get(company, "allow_holiday_payments", False)
	):
		if frappe.db.exists("Holiday", {"parent": holiday_list, "holiday_date": current.date()}):
			return rule
	return None


def is_otp_challenge(response):
	return isinstance(response, dict) and (
		response.get("otp_required") is True
		or response.get("status") == "OTP_REQUIRED"
		or response.get("payment_status") == "OTP_REQUIRED"
	)


class AUIndiaBankingConnector:
	@contextmanager
	def runtime_mode(self, order):
		original = self.bulk_transaction
		mode = order.get("aub_transfer_mode") or get(order.company, "default_transfer_mode", "Single")
		if mode not in ("Single", "Bulk"):
			frappe.throw(_("Transfer mode must be Single or Bulk."))
		if mode == "Bulk" and not frappe.db.get_value(
			"Connector Map", {"parent": "Connector Settings", "bank": self.bank}, "bulk_transaction"
		):
			frappe.throw(_("This bank connector does not support bulk payments."))
		self.bulk_transaction = int(mode == "Bulk")
		try:
			yield
		finally:
			self.bulk_transaction = original

	def get_payload(self, payment_order, action=None, otp=None):
		payload = super().get_payload(payment_order, action, otp)
		if (
			is_enabled(payment_order.company)
			and (self.get("action") or action) == "initiate_payment"
			and self.bulk_transaction
		):
			payload.doc.summary = [
				row
				for row in payload.doc.summary
				if row.payment_status == "Pending" and not row.payment_initiated
			]
		return payload

	def make_post_request(self, payment_order, otp=None, action=None, check_processed_payments=False):
		if not is_enabled(payment_order.company):
			return super().make_post_request(payment_order, otp, action, check_processed_payments)
		self.check_user_permission()
		if (action or self.get("action")) == "initiate_payment":
			frappe.db.get_value("Payment Order", payment_order.name, "name", for_update=True)
			payment_order.reload()
			check_release(payment_order)
			for row in payment_order.summary:
				rule = blocked_rule(payment_order.company, self.bank, row.mode_of_transfer)
				if rule is not None:
					payment_order.db_set(
						{
							"aub_banking_status": "Blocked by Window",
							"aub_window_checked_at": now_datetime(),
							"aub_cutoff_rule": rule.get("name"),
						},
						update_modified=False,
					)
					return {"blocked_by_window": True, "rule": rule.get("name")}
		with self.runtime_mode(payment_order):
			if action == "initiate_payment" and not payment_order.get("aub_transfer_mode"):
				payment_order.db_set(
					"aub_transfer_mode", "Bulk" if self.bulk_transaction else "Single", update_modified=False
				)
			self.flags.aub_otp_required = False
			if action == "initiate_payment":
				payment_order.db_set("aub_released_by", frappe.session.user, update_modified=False)
			result = super().make_post_request(payment_order, otp, action, check_processed_payments)
			return (
				{"otp_required": True} if self.flags.aub_otp_required or is_otp_challenge(result) else result
			)

	def make_single_request(self, payment_order, summary):
		if not is_enabled(payment_order.company):
			return super().make_single_request(payment_order, summary)
		if self.action == "initiate_payment":
			frappe.db.get_value("Payment Order", payment_order.name, "name", for_update=True)
			check_release(payment_order, background=True)
			summary.reload()
			if summary.payment_initiated or summary.payment_status != "Pending":
				return
			rule = blocked_rule(payment_order.company, self.bank, summary.mode_of_transfer)
			if rule is not None:
				payment_order.db_set("aub_banking_status", "Blocked by Window", update_modified=False)
				return {"blocked_by_window": True}
		if self.flags.aub_otp_required:
			return {"otp_required": True}
		original = self.bulk_transaction
		self.bulk_transaction = 0
		try:
			return super().make_single_request(payment_order, summary)
		finally:
			self.bulk_transaction = original

	def verify_response(self, response, payment_order):
		if (
			is_enabled(payment_order.company)
			and response.ok
			and is_otp_challenge(self.get_response_details(response))
		):
			self.flags.aub_otp_required = True
			return
		old = {row.name: row.payment_status for row in payment_order.summary}
		result = super().verify_response(response, payment_order)
		if is_enabled(payment_order.company):
			emit_status_changes(payment_order, old)
		return result

	def update_payment_status(self, payment_order):
		result = super().update_payment_status(payment_order)
		if is_enabled(payment_order.company):
			statuses = {row.payment_status for row in payment_order.summary}
			if statuses == {"Processed"}:
				status = "Paid"
			elif "Processed" in statuses:
				status = "Partly Paid"
			elif statuses and statuses <= {"Failed", "Rejected"}:
				status = "Failed"
			elif statuses & {"Initiated", "On Hold"}:
				status = "Released"
			else:
				return result
			payment_order.db_set("aub_banking_status", status, update_modified=False)
		return result
