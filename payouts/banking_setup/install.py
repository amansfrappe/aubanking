import frappe

from payouts.connector_extensions.install import setup_custom_fields
from payouts.payouts.install import setup as setup_payouts

ROLES = ("Bank Payout Maker", "Bank Payout Approver", "Banking Administrator")


def setup_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)


def setup():
	setup_roles()
	setup_custom_fields()
	setup_payouts()
