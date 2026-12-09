from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts.payment_order import check_release, validate_bank_account


class TestPaymentOrder(IntegrationTestCase):
	def test_draft_cannot_release(self):
		with self.assertRaises(frappe.ValidationError):
			check_release(frappe._dict(docstatus=0))

	def test_disabled_beneficiary_cannot_be_paid(self):
		account = frappe._dict(name="beneficiary", disabled=1, check_permission=Mock())
		with self.assertRaises(frappe.ValidationError):
			validate_bank_account(account, "company", "Supplier", "party")

	def test_configured_role_is_required(self):
		order = frappe._dict(docstatus=1, company="company", check_permission=Mock())
		with (
			patch("aubanking.payouts.payment_order.check_company"),
			patch("aubanking.payouts.payment_order.get", return_value="Custom Approver"),
			patch("frappe.get_roles", return_value=["Bank Payout Approver"]),
		):
			with self.assertRaises(frappe.PermissionError):
				check_release(order)
