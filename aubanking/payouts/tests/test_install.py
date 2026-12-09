import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts.install import setup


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
