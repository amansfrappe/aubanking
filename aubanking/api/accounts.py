import frappe

from aubanking.api import verify_account


@frappe.whitelist(methods=["POST"])
def verify(bank_account):
	return verify_account(bank_account)
