"""Published internal Python API for banking consumers."""

from datetime import date

import frappe

from aubanking.au_banking_setup.settings import get


def is_enabled(company: str) -> bool:
	"""Banking is enabled only for an India Company with effective enabled settings."""
	return bool(
		company
		and frappe.get_cached_value("Company", company, "country") == "India"
		and get(company, "enabled", False)
	)


def create_payment_order(
	company: str,
	bank_account: str,
	lines: list[dict],
	purpose: str,
	*,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	scheduled_on: date | None = None,
	submit: bool = True,
) -> str:
	from aubanking.payouts.creation import create_payment_order as create

	return create(
		company,
		bank_account,
		lines,
		purpose,
		reference_doctype=reference_doctype,
		reference_name=reference_name,
		scheduled_on=scheduled_on,
		submit=submit,
	)


def create_payment_order_from_bank_entry(journal_entry: str) -> str:
	from aubanking.payouts.creation import create_payment_order_from_bank_entry as create

	return create(journal_entry)


def release_payout(payment_order: str, *, transfer_mode: str, otp: str | None = None) -> dict:
	from aubanking.payouts.service import release_payout as release

	return release(payment_order, transfer_mode=transfer_mode, otp=otp)


def refresh_payout_status(payment_order: str) -> dict:
	from aubanking.payouts.service import refresh_payout_status as refresh

	return refresh(payment_order)


def retry_payout(payment_order: str, rows: list[str] | None = None, reason: str | None = None) -> dict:
	from aubanking.payouts.service import retry_payout as retry

	return retry(payment_order, rows=rows, reason=reason)


def verify_account(bank_account: str) -> dict:
	from aubanking.payouts.accounts import verify_account as verify

	return verify(bank_account)


def check_payment_window(company, bank, transfer_mode, at=None):
	from aubanking.payouts.window import check_payment_window as check

	return check(company, bank, transfer_mode, at)


def is_retry_allowed(payment_order, failure=None):
	from aubanking.payouts.attempts import is_retry_allowed as check

	return check(payment_order, failure)


@frappe.whitelist()
def get_bank_statement(
	bank_account_name,
	from_date=None,
	to_date=None,
	is_paginated=False,
	last_tran_id=None,
):
	from india_banking.india_banking.doctype.india_banking_connector.india_banking_connector import (
		get_bank_statement as fetch,
	)

	result = fetch(bank_account_name, from_date, to_date, is_paginated, last_tran_id)
	if result and (result.get("server_status") == "Failed" or result.get("status") == "Request Failure"):
		frappe.msgprint(result.get("message") or frappe._("Statement fetch failed."), indicator="red")
	return result
