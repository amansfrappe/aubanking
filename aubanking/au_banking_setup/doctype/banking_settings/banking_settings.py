from frappe.model.document import Document


class BankingSettings(Document):
	"""Global banking defaults."""

	au_explicit_zero = (
		"enabled",
		"validate_cutoff",
		"allow_holiday_payments",
		"maker_checker",
		"default_max_retry_attempts",
		"default_retry_delay_minutes",
	)
