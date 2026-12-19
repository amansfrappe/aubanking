import frappe
from frappe import _


def validate_duplicate(doc, method=None):
	if not frappe.db.exists("Connector Map", {"parent": "Connector Settings", "connector": doc.doctype}):
		return
	filters = {"account_number": doc.account_number, "name": ["!=", doc.name or ""]}
	if doc.meta.has_field("bulk_payment"):
		filters["bulk_payment"] = doc.get("bulk_payment") or 0
	if frappe.db.exists(doc.doctype, filters):
		frappe.throw(_("A connector already exists for this account and payment mode."))
