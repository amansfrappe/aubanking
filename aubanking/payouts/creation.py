"""Create vouchers through ERPNext and map them through india_banking."""

import json
from datetime import date

import frappe
from erpnext.accounts.party import get_party_account
from frappe import _
from frappe.utils import flt, today
from india_banking.overrides.payment_order import get_party_summary

from aubanking.au_banking_setup.settings import get
from aubanking.payouts.payment_order import check_company, require_role, validate_bank_account


def _check_reference(doctype, name):
	if bool(doctype) != bool(name):
		frappe.throw(_("Reference DocType and name must be supplied together."))
	if name:
		frappe.get_doc(doctype, name).check_permission("read")


def _party_account(line, company):
	if not line.get("party_bank_account") and not line.get("account_no"):
		name = frappe.db.get_value(
			"Bank Account",
			{"party_type": line["party_type"], "party": line["party"], "is_default": 1, "disabled": 0},
			"name",
		)
		line = {**line, "party_bank_account": name}
	if line.get("party_bank_account"):
		account = frappe.get_doc("Bank Account", line["party_bank_account"])
	else:
		for field in ("ifsc", "account_no", "account_holder"):
			if not line.get(field):
				frappe.throw(_("Provide a beneficiary Bank Account or IFSC, account number and holder."))
		filters = {
			"party_type": line["party_type"],
			"party": line["party"],
			"bank_account_no": line["account_no"],
			"branch_code": line["ifsc"],
			"company": company,
		}
		name = frappe.db.get_value("Bank Account", filters)
		if name:
			account = frappe.get_doc("Bank Account", name)
		else:
			from india_banking.india_banking.doc_events.bank_account.bank_account import (
				get_bank_details_from_branch_code,
			)

			details = get_bank_details_from_branch_code(line["ifsc"])
			bank = details.get("BANK")
			if not bank or not frappe.db.exists("Bank", bank):
				frappe.throw(_("Create the beneficiary Bank master before using this IFSC."))
			account = frappe.get_doc(
				{
					"doctype": "Bank Account",
					**filters,
					"account_name": line["account_holder"],
					"bank": bank,
					"is_default": 0,
				}
			).insert()
	validate_bank_account(account, company, line["party_type"], line["party"])
	return account


def _finish(
	order,
	company,
	bank_account,
	purpose,
	reference_doctype=None,
	reference_name=None,
	scheduled_on=None,
	submit=True,
):
	if not order.references:
		frappe.throw(_("No payable references were found."))
	order.company = company
	order.company_bank_account = bank_account.name
	order.company_bank = bank_account.bank
	order.account = bank_account.account
	order.posting_date = scheduled_on or today()
	from aubanking.payouts.sources import require_source

	order.aub_payout_source = require_source(purpose)
	order.aub_source_doctype = reference_doctype
	order.aub_source_name = reference_name
	order.default_mode_of_transfer = get(company, "default_mode_of_transfer")
	order.aub_transfer_mode = get(company, "default_transfer_mode", "Single")
	order.summarise_payment_based_on = frappe.db.get_single_value(
		"India Banking Settings", "summarise_payment_based_on"
	)
	order.set("summary", [])
	for row in (
		get_party_summary(
			json.dumps([r.as_dict() for r in order.references], default=str),
			bank_account.name,
			order.summarise_payment_based_on,
			order.default_mode_of_transfer,
		)
		or []
	):
		if not row.get("mode_of_transfer"):
			row["mode_of_transfer"] = order.default_mode_of_transfer
		row["payment_status"] = "Pending"
		order.append("summary", row)
	order.total = sum(row.amount for row in order.summary)
	order.insert()
	if submit:
		order.submit()
	return order.name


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
	require_role("Bank Payout Maker")
	check_company(company)
	_check_reference(reference_doctype, reference_name)
	if not purpose or not lines:
		frappe.throw(_("Purpose and payable lines are required."))
	bank = frappe.get_doc("Bank Account", bank_account)
	validate_bank_account(bank, company)
	order = frappe.new_doc("Payment Order")
	order.payment_order_type = "Payment Entry"
	order.status = "Pending"
	seen = set()
	for line in lines:
		amount = flt(line.get("amount"))
		if amount <= 0:
			frappe.throw(_("Payout amounts must be positive."))
		frappe.get_doc(line["party_type"], line["party"]).check_permission("read")
		_check_reference(line.get("reference_doctype"), line.get("reference_name"))
		if line.get("payment_entry"):
			entry = frappe.get_doc("Payment Entry", line["payment_entry"], for_update=True)
			entry.check_permission("read")
			if (
				entry.docstatus == 2
				or entry.payment_type != "Pay"
				or (entry.company, entry.bank_account, entry.party_type, entry.party)
				!= (company, bank.name, line["party_type"], line["party"])
				or flt(entry.paid_amount) != amount
			):
				frappe.throw(_("Payment Entry does not match the payout line."))
			party_bank = _party_account(
				{**line, "party_bank_account": line.get("party_bank_account") or entry.party_bank_account},
				company,
			)
		else:
			party_bank = _party_account(line, company)
			paid_to = line.get("account") or get_party_account(line["party_type"], line["party"], company)
			entry = frappe.get_doc(
				{
					"doctype": "Payment Entry",
					"payment_type": "Pay",
					"company": company,
					"posting_date": scheduled_on or today(),
					"party_type": line["party_type"],
					"party": line["party"],
					"bank_account": bank.name,
					"party_bank_account": party_bank.name,
					"paid_from": bank.account,
					"paid_to": paid_to,
					"paid_amount": amount,
					"received_amount": amount,
					"source_exchange_rate": 1,
					"target_exchange_rate": 1,
					"reference_no": line.get("reference_name") or purpose,
					"reference_date": scheduled_on or today(),
					"remarks": line.get("remarks"),
					"cost_center": frappe.get_cached_value("Company", company, "cost_center"),
				}
			)
			entry.insert()
		if entry.name in seen or frappe.db.exists(
			"Payment Order Reference", {"payment_entry": entry.name, "docstatus": ["!=", 2]}
		):
			frappe.throw(_("Payment Entry already belongs to a Payment Order."))
		seen.add(entry.name)
		order.append(
			"references",
			{
				"reference_doctype": "Payment Entry",
				"reference_name": entry.name,
				"payment_entry": entry.name,
				"party_type": entry.party_type,
				"party": entry.party,
				"bank_account": party_bank.name,
				"amount": entry.paid_amount_after_tax,
				"account": entry.paid_to,
				"cost_center": entry.cost_center,
				"project": entry.project,
			},
		)
	return _finish(order, company, bank, purpose, reference_doctype, reference_name, scheduled_on, submit)


def create_payment_order_from_bank_entry(journal_entry: str) -> str:
	from india_banking.overrides.journal_entry import make_payment_order as map_journal

	require_role("Bank Payout Maker")
	entry = frappe.get_doc("Journal Entry", journal_entry, for_update=True)
	entry.check_permission("read")
	check_company(entry.company)
	if entry.docstatus != 1 or entry.voucher_type != "Bank Entry":
		frappe.throw(_("A submitted Bank Entry is required."))
	if frappe.db.exists(
		"Payment Order Reference",
		{"reference_doctype": "Journal Entry", "reference_name": entry.name, "docstatus": ["!=", 2]},
	):
		frappe.throw(_("This Bank Entry already has a Payment Order."))
	accounts = {
		row.account
		for row in entry.accounts
		if row.credit > 0 and frappe.get_cached_value("Account", row.account, "account_type") == "Bank"
	}
	banks = (
		frappe.get_list(
			"Bank Account",
			filters={
				"company": entry.company,
				"is_company_account": 1,
				"disabled": 0,
				"account": ["in", list(accounts)],
			},
			pluck="name",
		)
		if accounts
		else []
	)
	if len(banks) != 1:
		frappe.throw(_("Bank Entry must identify exactly one Company Bank Account."))
	bank = frappe.get_doc("Bank Account", banks[0])
	validate_bank_account(bank, entry.company)
	for row in entry.accounts:
		if row.party and row.debit > 0:
			validate_bank_account(
				frappe.get_doc("Bank Account", row.bank_account), entry.company, row.party_type, row.party
			)
	return _finish(
		map_journal(entry.name), entry.company, bank, "Vendor", "Journal Entry", entry.name, submit=False
	)
