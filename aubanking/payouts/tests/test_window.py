from datetime import UTC, datetime
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts.window import check_payment_window


class TestWindow(IntegrationTestCase):
	def test_cutoff_skips_consecutive_holidays(self):
		rule = {"enabled": 1, "start_time": "09:00", "cutoff_time": "17:00", "holiday_list": "calendar"}
		values = {"validate_cutoff": True, "cutoff_rules": [rule], "banking_timezone": "UTC"}
		with (
			patch(
				"aubanking.payouts.window.get",
				side_effect=lambda company, field, default=None: values.get(field, default),
			),
			patch("aubanking.payouts.window.get_system_timezone", return_value="UTC"),
			patch(
				"frappe.get_all",
				return_value=[frappe._dict(holiday_date=datetime(2026, 1, day).date()) for day in (2, 3)],
			),
		):
			result = check_payment_window("company", "bank", "NEFT", datetime(2026, 1, 1, 18, tzinfo=UTC))
		self.assertFalse(result.allowed)
		self.assertEqual(result.next_open_at, datetime(2026, 1, 4, 9))

	def test_company_override_wins_over_single(self):
		self.addCleanup(frappe.db.rollback)
		name = "_Test Window " + frappe.generate_hash(length=6)
		frappe.get_doc(
			{
				"doctype": "Company",
				"name": name,
				"company_name": name,
				"abbr": frappe.generate_hash(length=5),
				"country": "India",
			}
		).db_insert()
		single = frappe.get_single("Banking Settings")
		single.update(
			{
				"validate_cutoff": 1,
				"banking_timezone": "UTC",
				"cutoff_rules": [{"start_time": "09:00", "cutoff_time": "17:00", "enabled": 1}],
			}
		)
		single.save()
		doc = frappe.get_doc(
			{
				"doctype": "Banking Company Settings",
				"company": name,
				"cutoff_rules": [{"start_time": "09:00", "cutoff_time": "12:00", "enabled": 1}],
			}
		).insert()
		at = datetime(2026, 1, 1, 14, tzinfo=UTC)
		self.assertFalse(check_payment_window(name, "bank", "NEFT", at).allowed)
		doc.cutoff_rules = []
		doc.save()
		self.assertTrue(check_payment_window(name, "bank", "NEFT", at).allowed)
