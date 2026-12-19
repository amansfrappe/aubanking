from frappe.model.document import Document


class PayoutAttempt(Document):
	"""Bank submission identity and confirmed outcome for one payout row."""
