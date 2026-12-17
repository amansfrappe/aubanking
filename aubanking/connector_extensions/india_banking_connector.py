"""Company-scoped guards around the dependency's request and status flow."""

from contextlib import contextmanager
from copy import copy

import frappe
from frappe import _
from requests.exceptions import ConnectionError as BankConnectionError
from requests.exceptions import Timeout

from aubanking.api import is_enabled
from aubanking.banking_setup.settings import get
from aubanking.payouts import attempts
from aubanking.payouts.payment_order import check_release, emit_status_changes
from aubanking.payouts.window import queue_if_closed


def is_otp_challenge(response):
	return isinstance(response, dict) and (
		response.get("otp_required") is True
		or response.get("status") == "OTP_REQUIRED"
		or response.get("payment_status") == "OTP_REQUIRED"
	)


class IndiaBankingConnectorMixin:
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
		if is_enabled(payment_order.company):
			for row in payload.doc.summary:
				attempt = attempts.latest(payment_order, row)
				if attempt:
					row.name = attempt.bank_reference
			if self.bulk_transaction and payload.doc.summary:
				batch = self.flags.aub_status_batch or next(
					(item.batch_reference for item in reversed(payment_order.get("aub_attempts") or [])), None
				)
				if batch:
					payload.doc.name = batch
					payload.doc.file_sequence_number = next(
						(
							item.file_sequence_number
							for item in payment_order.aub_attempts
							if item.batch_reference == batch and item.file_sequence_number
						),
						"",
					)
					refs = {
						item.bank_reference
						for item in payment_order.aub_attempts
						if item.batch_reference == batch
					}
					payload.doc.summary = [row for row in payload.doc.summary if row.name in refs]
					payload.doc.total = sum(row.amount for row in payload.doc.summary)
		return payload

	def make_post_request(self, payment_order, otp=None, action=None, check_processed_payments=False):
		if not is_enabled(payment_order.company):
			return super().make_post_request(payment_order, otp, action, check_processed_payments)
		self.check_user_permission()
		if (action or self.get("action")) == "initiate_payment":
			frappe.db.get_value("Payment Order", payment_order.name, "name", for_update=True)
			payment_order.reload()
			check_release(payment_order)
			payment_order.db_set("aub_released_by", frappe.session.user, update_modified=False)
			pending = [
				row
				for row in payment_order.summary
				if row.payment_status == "Pending" and not row.payment_initiated
			]
			if result := queue_if_closed(payment_order, self.bank, pending):
				return result
		with self.runtime_mode(payment_order):
			if action == "initiate_payment" and not payment_order.get("aub_transfer_mode"):
				payment_order.db_set(
					"aub_transfer_mode", "Bulk" if self.bulk_transaction else "Single", update_modified=False
				)
			self.flags.aub_otp_required = False
			if action == "initiate_payment":
				payment_order.db_set("aub_released_by", frappe.session.user, update_modified=False)
			if action == "initiate_payment" and self.bulk_transaction:
				attempts.begin(payment_order, pending)
			try:
				if (
					action == "get_payment_status"
					and self.bulk_transaction
					and payment_order.get("aub_attempts")
				):
					batches = {
						item.batch_reference
						for row in payment_order.summary
						if (item := attempts.latest(payment_order, row))
						and row.payment_status in ("Pending", "Initiated", "On Hold")
					}
					result = None
					for batch in batches:
						self.flags.aub_status_batch = batch
						result = super().make_post_request(
							payment_order, otp, action, check_processed_payments
						)
				else:
					result = super().make_post_request(payment_order, otp, action, check_processed_payments)
			except (Timeout, BankConnectionError) as error:
				if action != "initiate_payment":
					raise
				return attempts.unresolved(
					payment_order, pending, "Timeout" if isinstance(error, Timeout) else "Connection Error"
				)
			finally:
				self.flags.aub_status_batch = None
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
			if result := queue_if_closed(payment_order, self.bank, [summary]):
				return result
			attempts.begin(payment_order, [summary])
		if self.flags.aub_otp_required:
			return {"otp_required": True}
		original = self.bulk_transaction
		self.bulk_transaction = 0
		try:
			outgoing = copy(summary)
			if attempt := attempts.latest(payment_order, summary):
				outgoing.name = attempt.bank_reference
			try:
				return super().make_single_request(payment_order, outgoing)
			except (Timeout, BankConnectionError) as error:
				if self.action != "initiate_payment":
					raise
				return attempts.unresolved(
					payment_order, [summary], "Timeout" if isinstance(error, Timeout) else "Connection Error"
				)
		finally:
			self.bulk_transaction = original

	def verify_response(self, response, payment_order):
		if is_enabled(payment_order.company):
			frappe.db.get_value("Payment Order", payment_order.name, "name", for_update=True)
			payment_order.reload()
		if (
			is_enabled(payment_order.company)
			and response.ok
			and is_otp_challenge(self.get_response_details(response))
		):
			self.flags.aub_otp_required = True
			return
		if is_enabled(payment_order.company) and self.bulk_transaction:
			details = self.get_response_details(response)
			if details.get("file_sequence_number"):
				batch = self.flags.aub_status_batch or (
					payment_order.aub_attempts[-1].batch_reference
					if payment_order.get("aub_attempts")
					else None
				)
				for attempt in payment_order.get("aub_attempts") or []:
					if attempt.batch_reference == batch:
						attempt.db_set(
							"file_sequence_number", details.file_sequence_number, update_modified=False
						)
		old = {row.name: row.payment_status for row in payment_order.summary}
		self.flags.aub_response_order = payment_order
		try:
			result = super().verify_response(response, payment_order)
		finally:
			self.flags.aub_response_order = None
		if is_enabled(payment_order.company):
			emit_status_changes(payment_order, old)
			attempts.record_results(payment_order)
		return result

	def get_response_details(self, response):
		details = super().get_response_details(response)
		if getattr(self.flags, "aub_statement_fetch", False):
			self.flags.aub_statement_response = details
		order = self.flags.aub_response_order
		return attempts.map_response(order, details) if order and is_enabled(order.company) else details

	def get_bank_statement(
		self, bank_account, from_date=None, to_date=None, is_paginated=False, last_tran_id=None
	):
		self.flags.aub_statement_fetch = True
		self.flags.aub_statement_response = None
		try:
			super().get_bank_statement(bank_account, from_date, to_date, is_paginated, last_tran_id)
			return self.flags.aub_statement_response
		finally:
			self.flags.aub_statement_fetch = False
			self.flags.aub_statement_response = None

	def update_payment_status(self, payment_order):
		result = super().update_payment_status(payment_order)
		if is_enabled(payment_order.company):
			if payment_order.get("aub_banking_status") == "Queued" and any(
				row.payment_status == "Pending" and not row.payment_initiated for row in payment_order.summary
			):
				return result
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
