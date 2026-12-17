from frappe.model.document import Document

from aubanking.banking_setup.validation import validate_settings


class BankingCompanySettings(Document):
	"""Nullable Company overrides."""

	def validate(self):
		validate_settings(self)
