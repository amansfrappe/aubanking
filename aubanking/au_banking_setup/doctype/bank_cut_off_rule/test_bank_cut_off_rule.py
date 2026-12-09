import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_time


class TestBankCutoffRule(IntegrationTestCase):
	def test_parent_preserves_window_and_holiday_policy(self):
		self.addCleanup(frappe.db.rollback)
		settings = frappe.get_single("Banking Settings")
		settings.set("cutoff_rules", [])
		settings.append(
			"cutoff_rules", {"start_time": "08:30:00", "cutoff_time": "16:45:00", "allow_holiday_payment": 1}
		)
		settings.save()
		row = settings.reload().cutoff_rules[0]
		self.assertEqual(get_time(row.start_time), get_time("08:30:00"))
		self.assertEqual(get_time(row.cutoff_time), get_time("16:45:00"))
		self.assertEqual(row.allow_holiday_payment, 1)
