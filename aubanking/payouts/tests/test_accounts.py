from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts.accounts import validate_verification


class TestAccounts(IntegrationTestCase):
	def test_account_changes_clear_verification(self):
		old = frappe._dict(
			bank_account_no="123",
			branch_code="ABCD0123456",
			account_name="Example",
			aub_verified=1,
			aub_verified_on="2026-01-01",
			aub_name_as_per_bank="Example",
		)
		account = frappe._dict(old)
		account.bank_account_no = "456"
		account.get_doc_before_save = Mock(return_value=old)
		validate_verification(account)
		self.assertEqual(account.aub_verified, 0)
		self.assertIsNone(account.aub_verified_on)
		self.assertIsNone(account.aub_name_as_per_bank)

	def test_manual_verification_requires_approver(self):
		account = frappe._dict(aub_verified=1, get_doc_before_save=Mock(return_value=None))
		with patch("frappe.get_roles", return_value=["Bank Payout Maker"]):
			with self.assertRaises(frappe.PermissionError):
				validate_verification(account)
