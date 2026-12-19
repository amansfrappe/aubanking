from frappe.model.document import Document

from payouts.banking_setup.validation import validate_counts


class PaymentRetryRule(Document):
	"""Operator-configured banking rule."""

	def validate(self):
		validate_counts(self, ("max_attempts", "retry_after_minutes"))
