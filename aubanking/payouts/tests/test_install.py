from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts.install import setup
from aubanking.payouts.sources import require_source


class TestInstall(IntegrationTestCase):
	def test_installer_grants_maker_submission_not_approver_creation(self):
		setup()
		maker = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "Payment Order", "role": "Bank Payout Maker"},
			["create", "submit"],
			as_dict=True,
		)
		approver = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "Payment Order", "role": "Bank Payout Approver"},
			["write", "create"],
			as_dict=True,
		)
		self.assertEqual((maker.create, maker.submit), (1, 1))
		self.assertEqual((approver.write, approver.create), (1, 0))

	def test_account_verification_exists_without_aufees_and_stays_unique(self):
		self.addCleanup(setup)
		frappe.delete_doc("Payout Source", "Account Verification", ignore_permissions=True, force=True)
		hooks = frappe.get_hooks
		hidden = patch(
			"frappe.get_hooks",
			side_effect=lambda name=None, *args, **kwargs: {}
			if name == "aubanking_payout_sources"
			else hooks(name, *args, **kwargs),
		)
		with hidden:
			with self.assertRaises(frappe.ValidationError):
				require_source("Account Verification")
			setup()
			setup()
			require_source("Account Verification")
		self.assertEqual(frappe.db.count("Payout Source", {"name": "Account Verification"}), 1)
		with hidden:
			setup()
		self.assertEqual(frappe.db.count("Payout Source", {"name": "Account Verification"}), 1)

	def test_aufees_hook_and_installer_share_one_master(self):
		self.addCleanup(setup)
		frappe.delete_doc("Payout Source", "Account Verification", ignore_permissions=True, force=True)
		hooks = frappe.get_hooks
		registered = patch(
			"frappe.get_hooks",
			side_effect=lambda name=None, *args, **kwargs: {"Account Verification": [""]}
			if name == "aubanking_payout_sources"
			else hooks(name, *args, **kwargs),
		)
		with registered:
			setup()
			setup()
			require_source("Account Verification")
		self.assertEqual(frappe.db.count("Payout Source", {"name": "Account Verification"}), 1)
