from frappe.model.document import Document

from aubanking.au_banking_setup.validation import validate_settings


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

	def validate(self):
		validate_settings(self)
