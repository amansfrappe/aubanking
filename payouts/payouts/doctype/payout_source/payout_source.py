from frappe.model.document import Document


class PayoutSource(Document):
	"""Global producer codes; executable handlers come only from installed hooks."""
