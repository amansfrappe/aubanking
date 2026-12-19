"""Internal settings API. Callers enforce their own Company permissions."""

from types import MappingProxyType

import frappe
from frappe import get_installed_apps
from frappe.utils import cint

COMPANY_SETTINGS = "Banking Company Settings"
SINGLE_SETTINGS = "Banking Settings"
BOOLEAN_FIELDS = frozenset(("enabled", "validate_cutoff", "allow_holiday_payments", "maker_checker"))


def get(company: str | None, fieldname: str, default=None):
	"""Resolve Company → parents → Single, using campuscore when installed."""
	if "campuscore" in get_installed_apps():
		from campuscore.config import get as resolve

		value = resolve(company, COMPANY_SETTINGS, fieldname, default)
	else:
		value = _resolve(company, fieldname, default)
		if isinstance(value, list):
			value = tuple(MappingProxyType(row.as_dict()) for row in value)
	if fieldname in BOOLEAN_FIELDS and value is not None:
		return value in ("Yes", "1", 1, True)
	if fieldname in ("default_max_retry_attempts", "default_retry_delay_minutes") and value not in (None, ""):
		return cint(value)
	if value in (None, ""):
		if fieldname == "banking_timezone":
			return frappe.db.get_single_value("System Settings", "time_zone") or default
		if fieldname == "bank_holiday_list" and company:
			return frappe.get_cached_value("Company", company, "default_holiday_list") or default
	return value


def _resolve(company, fieldname, default):
	field = frappe.get_meta(COMPANY_SETTINGS).get_field(fieldname)
	if not field:
		raise frappe.ValidationError(f"Unknown banking setting: {fieldname}")
	while company:
		if frappe.db.exists(COMPANY_SETTINGS, company):
			value = frappe.get_doc(COMPANY_SETTINGS, company).get(fieldname)
			if value not in (None, "", []) and not (
				field.fieldtype in ("Int", "Float", "Check") and value == 0
			):
				return value
		company = frappe.get_cached_value("Company", company, "parent_company")
	value = frappe.get_single(SINGLE_SETTINGS).get(fieldname)
	return default if value in (None, "", []) else value
