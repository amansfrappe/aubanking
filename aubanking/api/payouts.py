import frappe

from aubanking import api
from aubanking.au_banking_setup.settings import get


@frappe.whitelist(methods=["POST"])
def create_from_bank_entry(journal_entry):
	return api.create_payment_order_from_bank_entry(journal_entry)


@frappe.whitelist(methods=["POST"])
def release(payment_order, transfer_mode, otp=None):
	return api.release_payout(payment_order, transfer_mode=transfer_mode, otp=otp)


@frappe.whitelist(methods=["POST"])
def refresh_status(payment_order):
	return api.refresh_payout_status(payment_order)


@frappe.whitelist(methods=["POST"])
def retry(payment_order, rows=None, reason=None):
	return api.retry_payout(
		payment_order, rows=frappe.parse_json(rows) if isinstance(rows, str) else rows, reason=reason
	)


@frappe.whitelist()
def permissions(payment_order):
	order = frappe.get_doc("Payment Order", payment_order)
	order.check_permission("read")
	frappe.get_doc("Company", order.company).check_permission("read")
	roles = frappe.get_roles()
	approver = get(order.company, "release_role", "Bank Payout Approver") in roles
	maker = frappe.session.user in (order.owner, order.aub_created_by_maker)
	return {
		"enabled": api.is_enabled(order.company),
		"can_release": approver
		and (not get(order.company, "maker_checker", True) or not maker)
		and order.has_permission("write"),
		"can_refresh": (approver or "Bank Payout Maker" in roles) and order.has_permission("write"),
		"transfer_mode": order.aub_transfer_mode or get(order.company, "default_transfer_mode", "Single"),
	}


@frappe.whitelist()
def check_window(company, bank, transfer_mode):
	from aubanking.payouts.payment_order import check_company, require_role

	check_company(company)
	require_role("Bank Payout Maker", get(company, "release_role", "Bank Payout Approver"))
	return api.check_payment_window(company, bank, transfer_mode)
