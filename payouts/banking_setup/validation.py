import frappe
from frappe import _
from frappe.utils import get_time


def validate_counts(doc, fields):
	for field in fields:
		value = doc.get(field)
		value = "" if value is None else str(value).strip()
		if value and (not value.isascii() or not value.isdecimal()):
			frappe.throw(_("{0} must be a non-negative whole number.").format(doc.meta.get_label(field)))
		doc.set(field, str(int(value)) if value else "")


def validate_settings(doc):
	validate_counts(doc, ("default_max_retry_attempts", "default_retry_delay_minutes"))
	for row in doc.retry_rules:
		validate_counts(row, ("max_attempts", "retry_after_minutes"))
	for row in doc.cutoff_rules:
		if row.start_time and row.cutoff_time and get_time(row.start_time) > get_time(row.cutoff_time):
			frappe.throw(_("Bank window start must not be after its cut-off."))
