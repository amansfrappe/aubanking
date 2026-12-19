"""Optional payout producers register handlers through aubanking_payout_sources."""

import frappe
from frappe import _

ACCOUNT_VERIFICATION = "Account Verification"


def registry():
	result = {}
	for code, handlers in frappe.get_hooks("aubanking_payout_sources", {}).items():
		paths = handlers if isinstance(handlers, (list, tuple)) else [handlers]
		paths = list(dict.fromkeys(path for path in paths if path))
		if len(paths) > 1:
			frappe.throw(f"Payout Source {code} has conflicting registered handlers.")
		result[code] = paths[0] if paths else None
	return result


def require_source(code):
	if not code or not frappe.db.exists("Payout Source", code):
		frappe.throw(
			_("Payout Source {0} is not registered. Register it before creating a payout.").format(code)
		)
	return code


def ensure_source(code):
	if code and not frappe.db.exists("Payout Source", code):
		frappe.get_doc({"doctype": "Payout Source", "source_code": code}).insert(ignore_permissions=True)


def sync():
	for code in registry():
		ensure_source(code)


def preserve_existing_sources():
	"""Run before changing the source Custom Field to Link, including upgrades."""
	if not frappe.db.has_column("Payment Order", "aub_payout_source"):
		return
	for row in frappe.get_all("Payment Order", fields=["aub_payout_source"], distinct=True):
		ensure_source(row.aub_payout_source)
	field = frappe.db.get_value(
		"Custom Field",
		{"dt": "Payment Order", "fieldname": "aub_payout_source"},
		["name", "fieldtype"],
		as_dict=True,
	)
	if field and field.fieldtype == "Data":
		# Both types use the same varchar column; migrate metadata only after seeding every target.
		frappe.db.set_value("Custom Field", field.name, {"fieldtype": "Link", "options": "Payout Source"})
		frappe.clear_cache(doctype="Payment Order")


def notify(order, changes):
	path = registry().get(order.get("aub_payout_source"))
	if not path or not changes:
		return
	handler = frappe.get_attr(path)()
	if callback := getattr(handler, "on_status", None):
		for row_id, old, new in changes:
			callback(order.name, row_id, old, new)
	terminal = {"Processed", "Failed", "Rejected"}
	if order.summary and all(row.payment_status in terminal for row in order.summary):
		if callback := getattr(handler, "on_order_closed", None):
			callback(order.name)
