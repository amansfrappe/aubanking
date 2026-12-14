"""Optional connector account inquiry, with explicit manual verification fallback."""

import frappe
from frappe import _
from frappe.utils import now_datetime
from india_banking.india_banking.doctype.india_banking_connector.india_banking_connector import (
	get_bank_connector,
)

from aubanking.au_banking_setup.settings import get
from aubanking.payouts.payment_order import check_company, require_role, validate_bank_account


def verify_account(bank_account: str) -> dict:
	require_role("Bank Payout Maker", "Bank Payout Approver")
	account = frappe.get_doc("Bank Account", bank_account)
	account.check_permission("write")
	company = account.company
	if not company:
		frappe.throw(_("Set the Bank Account Company before requesting verification."))
	check_company(company)
	from aubanking.payouts.sources import ACCOUNT_VERIFICATION, require_source

	require_source(ACCOUNT_VERIFICATION)
	validate_bank_account(account, company, account.party_type, account.party)
	result = {
		"verified": bool(account.aub_verified),
		"name_as_per_bank": account.aub_name_as_per_bank or "",
		"method": "manual",
	}
	if get(company, "account_verification", "None") != "Name inquiry":
		return result
	bank = (
		account.name
		if account.is_company_account
		else frappe.db.get_value(
			"Bank Account",
			{"company": company, "is_company_account": 1, "is_default": 1, "disabled": 0},
			"name",
		)
	)
	if not bank:
		frappe.throw(_("Configure a default Company Bank Account for name inquiry."))
	connector = get_bank_connector(bank, company)
	inquiry = getattr(connector, "verify_account", None)
	if not callable(inquiry):
		return result
	response = inquiry(account)
	if not isinstance(response, dict) or not isinstance(response.get("verified"), bool):
		frappe.throw(_("The account inquiry returned an invalid result."))
	result = {
		"verified": response["verified"],
		"name_as_per_bank": response.get("name_as_per_bank") or "",
		"method": "name inquiry",
	}
	account.db_set(
		{
			"aub_verified": int(result["verified"]),
			"aub_verified_on": now_datetime() if result["verified"] else None,
			"aub_name_as_per_bank": result["name_as_per_bank"],
		}
	)
	return result


def validate_verification(account, method=None):
	old = account.get_doc_before_save()
	changed = any(
		account.get(field) != (old.get(field) if old else None)
		for field in ("aub_verified", "aub_verified_on", "aub_name_as_per_bank")
		if account.get(field) or (old and old.get(field))
	)
	if changed:
		require_role("Bank Payout Approver")
		check_company(account.company)
		account.aub_verified_on = now_datetime() if account.aub_verified else None
	if old and any(
		account.get(field) != old.get(field) for field in ("bank_account_no", "branch_code", "account_name")
	):
		account.aub_verified = 0
		account.aub_verified_on = None
		account.aub_name_as_per_bank = None
