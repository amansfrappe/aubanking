"""Published internal Python API for banking consumers."""

import frappe

from aubanking.au_banking_setup.settings import get


def is_enabled(company: str) -> bool:
	"""Banking is enabled only for an India Company with effective enabled settings."""
	return bool(
		company
		and frappe.get_cached_value("Company", company, "country") == "India"
		and get(company, "enabled", False)
	)
