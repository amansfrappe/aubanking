import frappe
from frappe import _
from frappe.model.document import Document


class BankingCompanySettings(Document):
	"""Nullable Company overrides."""

	def validate(self):
		for field in ("default_max_retry_attempts", "default_retry_delay_minutes"):
			value = self.get(field)
			value = "" if value is None else str(value).strip()
			if value and (not value.isascii() or not value.isdecimal()):
				frappe.throw(_("{0} must be a non-negative whole number.").format(self.meta.get_label(field)))
			self.set(field, str(int(value)) if value else "")
