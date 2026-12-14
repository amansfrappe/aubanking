import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission, update_permission_property

from aubanking.payouts.sources import ACCOUNT_VERIFICATION, ensure_source, preserve_existing_sources, sync

CUSTOM_FIELDS = {
	"Payment Order Summary": [
		{
			"fieldname": "aub_retry_pending",
			"label": "Retry Pending",
			"fieldtype": "Check",
			"hidden": 1,
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
		},
	],
	"Payment Order": [
		{
			"fieldname": "aub_attempts",
			"label": "Payout Attempts",
			"fieldtype": "Table",
			"options": "Payout Attempt",
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "aub_next_open_at",
			"label": "Next Payment Window",
			"fieldtype": "Datetime",
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "aub_next_retry_at",
			"label": "Next Retry",
			"fieldtype": "Datetime",
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "aub_payout_source",
			"label": "Payout Source",
			"fieldtype": "Link",
			"options": "Payout Source",
			"read_only": 1,
		},
		{
			"fieldname": "aub_source_doctype",
			"label": "Source DocType",
			"fieldtype": "Link",
			"options": "DocType",
			"read_only": 1,
		},
		{
			"fieldname": "aub_source_name",
			"label": "Source",
			"fieldtype": "Dynamic Link",
			"options": "aub_source_doctype",
			"read_only": 1,
		},
		{
			"fieldname": "aub_created_by_maker",
			"label": "Submitted By",
			"fieldtype": "Link",
			"options": "User",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "aub_released_by",
			"label": "Released By",
			"fieldtype": "Link",
			"options": "User",
			"read_only": 1,
			"no_copy": 1,
			"allow_on_submit": 1,
		},
	],
	"Bank Account": [
		{"fieldname": "aub_verified", "label": "Verified", "fieldtype": "Check"},
		{"fieldname": "aub_verified_on", "label": "Verified On", "fieldtype": "Datetime", "read_only": 1},
		{
			"fieldname": "aub_name_as_per_bank",
			"label": "Name as per Bank",
			"fieldtype": "Data",
			"read_only": 1,
		},
	],
}


def setup():
	preserve_existing_sources()
	sync()
	ensure_source(ACCOUNT_VERIFICATION)
	create_custom_fields(CUSTOM_FIELDS)
	permissions = {
		"Payment Order": {
			"Bank Payout Maker": ("read", "write", "create", "submit"),
			"Bank Payout Approver": ("read", "write"),
		},
		"Payment Entry": {
			"Bank Payout Maker": ("read", "write", "create"),
			"Bank Payout Approver": ("read",),
		},
		"Journal Entry": {"Bank Payout Maker": ("read",)},
		"Bank Account": {
			"Bank Payout Maker": ("read", "write", "create"),
			"Bank Payout Approver": ("read", "write"),
		},
		"Company": {"Bank Payout Maker": ("read",), "Bank Payout Approver": ("read",)},
	}
	for doctype, roles in permissions.items():
		for role, rights in roles.items():
			if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
				add_permission(doctype, role)
			for right in rights:
				update_permission_property(doctype, role, 0, right, 1)
