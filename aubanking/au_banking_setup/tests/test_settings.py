from contextlib import nullcontext
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_time

from aubanking.au_banking_setup import settings
from aubanking.au_banking_setup.install import ROLES, setup
from aubanking.connector_extensions.install import CUSTOM_FIELDS


class TestBankingSettings(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.db.rollback)
		self.previous_ignore_coa = frappe.flags.ignore_chart_of_accounts
		frappe.flags.ignore_chart_of_accounts = True
		self.addCleanup(setattr, frappe.flags, "ignore_chart_of_accounts", self.previous_ignore_coa)
		self.group = self.company("Group", is_group=1)
		self.school = self.company("School", self.group.name, is_group=1)
		self.branch = self.company("Branch", self.school.name)
		self.system_timezone = frappe.db.get_single_value("System Settings", "time_zone")
		self.addCleanup(self._restore_system_timezone)
		self.single = frappe.get_single("Banking Settings")
		self.single.update(
			{
				"default_max_retry_attempts": 3,
				"enabled": 0,
				"validate_cutoff": 0,
				"banking_timezone": "",
				"bank_holiday_list": "",
				"cutoff_rules": [],
				"retry_rules": [],
			}
		)
		self.single.save()
		if "aufrappe" in frappe.get_installed_apps():
			from aufrappe.config import invalidate

			invalidate()
			self.addCleanup(invalidate)

	def _restore_system_timezone(self):
		frappe.db.set_single_value("System Settings", "time_zone", self.system_timezone or "")
		frappe.clear_cache()

	def company(self, label, parent=None, is_group=0):
		suffix = frappe.generate_hash(length=6)
		return frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": f"_Test Banking {label} {suffix}",
				"abbr": suffix,
				"country": "India",
				"default_currency": "INR",
				"parent_company": parent,
				"is_group": is_group,
			}
		).insert()

	def override(self, company, **values):
		return frappe.get_doc(
			{"doctype": "Banking Company Settings", "company": company.name, **values}
		).insert()

	def assert_resolution(self):
		group = self.override(self.group, default_max_retry_attempts="7", enabled="Yes")
		school = self.override(self.school, default_max_retry_attempts="5")
		branch = self.override(self.branch, default_max_retry_attempts="2", enabled="No")
		for doc, expected in ((branch, 2), (school, 5), (group, 7)):
			self.assertEqual(settings.get(self.branch.name, "default_max_retry_attempts"), expected)
			doc.default_max_retry_attempts = ""
			doc.save()
		self.assertEqual(settings.get(self.branch.name, "default_max_retry_attempts"), 3)
		self.assertIs(settings.get(self.branch.name, "enabled"), False)
		branch.enabled = ""
		branch.save()
		self.assertIs(settings.get(self.branch.name, "enabled"), True)
		self.assertIs(settings.get(None, "validate_cutoff", True), False)
		self.assertEqual(
			settings.get(self.branch.name, "banking_timezone"),
			frappe.db.get_single_value("System Settings", "time_zone"),
		)
		self.assertEqual(settings.get(None, "bank_holiday_list", "fallback"), "fallback")

	def test_resolution_without_aufrappe(self):
		with patch.object(settings, "get_installed_apps", return_value=[]):
			self.assert_resolution()

	def test_resolution_with_aufrappe(self):
		if "aufrappe" not in frappe.get_installed_apps():
			self.skipTest("Optional aufrappe integration is not installed")
		self.assert_resolution()

	def test_timezone_uses_configured_system_timezone(self):
		self._set_system_timezone("UTC")
		self.assertEqual(settings.get(self.branch.name, "banking_timezone"), "UTC")

	def test_timezone_uses_explicit_default_when_system_timezone_is_unset(self):
		self._set_system_timezone("")
		self.assertEqual(settings.get(self.branch.name, "banking_timezone", "Europe/London"), "Europe/London")

	def test_timezone_is_none_when_system_timezone_and_default_are_unset(self):
		self._set_system_timezone("")
		self.assertIsNone(settings.get(self.branch.name, "banking_timezone"))

	def _set_system_timezone(self, value):
		frappe.db.set_single_value("System Settings", "time_zone", value)
		frappe.clear_cache()

	def test_rule_tables_replace_instead_of_merge(self):
		self.single.append("cutoff_rules", {"start_time": "08:00:00", "cutoff_time": "17:00:00"})
		self.single.save()
		school = self.override(
			self.school, cutoff_rules=[{"start_time": "09:00:00", "cutoff_time": "16:00:00"}]
		)
		branch = self.override(
			self.branch, cutoff_rules=[{"start_time": "10:00:00", "cutoff_time": "15:00:00"}]
		)
		for doc, expected in ((branch, "10:00:00"), (school, "09:00:00")):
			for optional in (False, True):
				if optional and "aufrappe" not in frappe.get_installed_apps():
					continue
				with (
					nullcontext()
					if optional
					else patch.object(settings, "get_installed_apps", return_value=[])
				):
					rows = settings.get(self.branch.name, "cutoff_rules")
					self.assertEqual([get_time(row["start_time"]) for row in rows], [get_time(expected)])
			doc.cutoff_rules = []
			doc.save()
		self.assertEqual(
			[get_time(row["start_time"]) for row in settings.get(self.branch.name, "cutoff_rules")],
			[get_time("08:00:00")],
		)

	def test_install_is_idempotent_and_preserves_configuration(self):
		self.single.default_max_retry_attempts = 8
		self.single.save()
		setup()
		setup()
		for role in ROLES:
			self.assertEqual(frappe.db.count("Role", {"role_name": role}), 1)
		for doctype, fields in CUSTOM_FIELDS.items():
			for field in fields:
				self.assertEqual(
					frappe.db.count("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]}), 1
				)
		self.assertEqual(frappe.get_single("Banking Settings").default_max_retry_attempts, "8")

	def test_blank_retry_overrides_inherit_and_zero_is_explicit(self):
		self.single.default_retry_delay_minutes = 30
		self.single.save()
		branch = self.override(self.branch)
		for optional in (False, True):
			with nullcontext() if optional else patch.object(settings, "get_installed_apps", return_value=[]):
				self.assertEqual(settings.get(self.branch.name, "default_max_retry_attempts"), 3)
				self.assertEqual(settings.get(self.branch.name, "default_retry_delay_minutes"), 30)
		branch.default_max_retry_attempts = "0"
		branch.default_retry_delay_minutes = "0"
		branch.save()
		for optional in (False, True):
			with nullcontext() if optional else patch.object(settings, "get_installed_apps", return_value=[]):
				self.assertEqual(settings.get(self.branch.name, "default_max_retry_attempts"), 0)
				self.assertEqual(settings.get(self.branch.name, "default_retry_delay_minutes"), 0)

	def test_retry_overrides_reject_invalid_counts(self):
		for field in ("default_max_retry_attempts", "default_retry_delay_minutes"):
			for value in ("abc", "-1", "1.5"):
				with self.subTest(field=field, value=value), self.assertRaises(frappe.ValidationError):
					self.override(self.branch, **{field: value})
		branch = self.override(
			self.branch, default_max_retry_attempts=" 007 ", default_retry_delay_minutes=" 3000 "
		)
		self.assertEqual(branch.default_max_retry_attempts, "7")
		self.assertEqual(settings.get(self.branch.name, "default_retry_delay_minutes"), 3000)
