from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.connector_extensions.bank_connector import validate_duplicate


class TestBankConnector(IntegrationTestCase):
	def test_duplicate_account_and_mode_rejected(self):
		doc = frappe._dict(
			doctype="ICICI Connector", name="new", account_number="123", bulk_payment=1, meta=Mock()
		)
		with patch("frappe.db.exists", side_effect=[True, True]):
			with self.assertRaises(frappe.ValidationError):
				validate_duplicate(doc)

	def test_different_mode_can_use_same_account(self):
		doc = frappe._dict(
			doctype="ICICI Connector", name="new", account_number="123", bulk_payment=1, meta=Mock()
		)
		with patch("frappe.db.exists", side_effect=[True, False]) as exists:
			validate_duplicate(doc)
		self.assertEqual(
			exists.call_args.args[1], {"account_number": "123", "name": ["!=", "new"], "bulk_payment": 1}
		)
