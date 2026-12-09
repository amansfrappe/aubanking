import json
from datetime import UTC, datetime, timezone
from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase
from india_banking.india_banking.doctype.india_banking_connector.india_banking_connector import (
	IndiaBankingConnector,
)

from aubanking.connector_extensions.india_banking_connector import AUIndiaBankingConnector, blocked_rule

MODULE = "aubanking.connector_extensions.india_banking_connector"
UPSTREAM = "india_banking.india_banking.doctype.india_banking_connector.india_banking_connector"


class Connector(AUIndiaBankingConnector, IndiaBankingConnector):
	@property
	def headers(self):
		return {}

	def check_user_permission(self):
		pass

	def get_payload(self, order, action=None, otp=None):
		return frappe._dict(bulk_transaction=self.bulk_transaction)


class TestExecution(IntegrationTestCase):
	def setUp(self):
		self.connector = Connector(
			{
				"doctype": "India Banking Connector",
				"bank": "Example Bank",
				"bulk_transaction": 0,
				"url": "https://bank.invalid",
				"allow_special_characters_in_account_names": 1,
			}
		)
		self.row = frappe.get_doc(
			dict(
				doctype="Payment Order Summary",
				name="row",
				mode_of_transfer="NEFT",
				payment_status="Pending",
				payment_initiated=0,
				party_type="Supplier",
				party="supplier",
				bank_account="account",
			)
		)
		self.order = frappe._dict(
			company="Example Company",
			name="order",
			doctype="Payment Order",
			aub_transfer_mode="Bulk",
			summary=[self.row],
			db_set=Mock(),
			reload=Mock(),
		)
		self.enabled = patch(f"{MODULE}.is_enabled", return_value=True)
		self.enabled.start()
		self.addCleanup(self.enabled.stop)
		guard = patch(f"{MODULE}.check_release")
		guard.start()
		self.addCleanup(guard.stop)
		reload_row = patch.object(self.row, "reload")
		reload_row.start()
		self.addCleanup(reload_row.stop)

	def test_window_blocks_before_http(self):
		with (
			patch(f"{MODULE}.blocked_rule", return_value={"name": "window"}),
			patch(f"{UPSTREAM}.request.post") as post,
		):
			result = self.connector.make_post_request(self.order, action="initiate_payment")
		self.assertTrue(result["blocked_by_window"])
		post.assert_not_called()
		self.assertEqual(self.order.db_set.call_args.args[0]["aub_banking_status"], "Blocked by Window")

	def test_runtime_bulk_and_single_payloads(self):
		for mode in ("Bulk", "Single"):
			with (
				self.subTest(mode=mode),
				patch(f"{MODULE}.blocked_rule", return_value=None),
				patch("frappe.db.get_value", return_value=1),
				patch(f"{UPSTREAM}.get_bank_address_details", return_value={}),
				patch(f"{UPSTREAM}.create_api_log"),
				patch(f"{UPSTREAM}.request.post", return_value=Mock(ok=True)) as post,
				patch.object(self.connector, "verify_response"),
				patch.object(self.connector, "check_payment_delay"),
			):
				self.order.aub_transfer_mode = mode
				self.connector.make_post_request(self.order, action="initiate_payment")
				payload = json.loads(post.call_args.kwargs["data"])
				self.assertEqual(payload["bulk_transaction"], int(mode == "Bulk"))
				self.assertEqual(self.connector.bulk_transaction, 0)

	def test_otp_does_not_mark_payment_released(self):
		response = Mock(ok=True)
		response.json.return_value = {"message": {"otp_required": True}}
		with (
			patch(f"{MODULE}.blocked_rule", return_value=None),
			patch("frappe.db.get_value", return_value=1),
			patch(f"{UPSTREAM}.create_api_log"),
			patch(f"{UPSTREAM}.request.post", return_value=response),
		):
			result = self.connector.make_post_request(self.order, action="initiate_payment")
		self.assertEqual(result, {"otp_required": True})
		self.assertNotIn("aub_banking_status", [call.args[0] for call in self.order.db_set.call_args_list])

	def test_status_aggregation(self):
		for states, expected in [
			(["Processed"], "Paid"),
			(["Processed", "Pending"], "Partly Paid"),
			(["Failed", "Rejected"], "Failed"),
			(["Initiated"], "Released"),
		]:
			self.order.summary = [frappe._dict(payment_status=s) for s in states]
			with patch("frappe.db.set_value"):
				self.connector.update_payment_status(self.order)
			self.assertEqual(self.order.db_set.call_args.args[1], expected)

	def test_window_uses_exact_mode_and_timezone(self):
		rule = {
			"name": "window",
			"enabled": 1,
			"bank": "Example Bank",
			"transfer_mode": "NEFT",
			"start_time": "09:00:00",
			"cutoff_time": "17:00:00",
		}
		settings = {"validate_cutoff": True, "cutoff_rules": [rule], "banking_timezone": "Asia/Kolkata"}
		with patch(
			f"{MODULE}.get", side_effect=lambda company, field, default=None: settings.get(field, default)
		):
			self.assertEqual(
				blocked_rule("company", "Example Bank", "NEFT", datetime(2026, 1, 1, 0, tzinfo=UTC)), rule
			)
			self.assertIsNone(
				blocked_rule("company", "Example Bank", "NEFT", datetime(2026, 1, 1, 5, tzinfo=UTC))
			)
			self.assertIsNone(
				blocked_rule("company", "Example Bank", "RTGS", datetime(2026, 1, 1, 0, tzinfo=UTC))
			)

	def test_background_single_never_sends_bulk_payload(self):
		self.connector.bulk_transaction = 1
		self.connector.action = "initiate_payment"
		with (
			patch(f"{MODULE}.blocked_rule", return_value=None),
			patch("frappe.db.get_value", return_value="Example Supplier"),
			patch(f"{UPSTREAM}.get_bank_address_details", return_value={}),
			patch(f"{UPSTREAM}.create_api_log"),
			patch(f"{UPSTREAM}.request.post") as post,
			patch.object(self.connector, "verify_response"),
		):
			self.connector.make_single_request(self.order, self.row)
		self.assertEqual(json.loads(post.call_args.kwargs["data"])["bulk_transaction"], 0)
		self.assertEqual(self.connector.bulk_transaction, 1)

	def test_disabled_company_keeps_dependency_behavior(self):
		with (
			patch(f"{MODULE}.is_enabled", return_value=False),
			patch.object(IndiaBankingConnector, "make_post_request", return_value="unchanged") as upstream,
			patch(f"{MODULE}.blocked_rule") as window,
		):
			self.assertEqual(
				self.connector.make_post_request(self.order, action="initiate_payment"), "unchanged"
			)
		upstream.assert_called_once()
		window.assert_not_called()

	def test_transport_failure_restores_runtime_mode(self):
		with (
			patch(f"{MODULE}.blocked_rule", return_value=None),
			patch("frappe.db.get_value", return_value=1),
			patch(f"{UPSTREAM}.request.post", side_effect=TimeoutError),
		):
			with self.assertRaises(TimeoutError):
				self.connector.make_post_request(self.order, action="initiate_payment")
		self.assertEqual(self.connector.bulk_transaction, 0)

	def test_unsupported_bulk_never_calls_bank(self):
		with (
			patch(f"{MODULE}.blocked_rule", return_value=None),
			patch("frappe.db.get_value", return_value=0),
			patch(f"{UPSTREAM}.request.post") as post,
		):
			with self.assertRaises(frappe.ValidationError):
				self.connector.make_post_request(self.order, action="initiate_payment")
		post.assert_not_called()

	def test_holiday_blocks_unless_allowed(self):
		rule = {"enabled": 1, "transfer_mode": "NEFT", "holiday_list": "calendar"}
		settings = {"validate_cutoff": True, "cutoff_rules": [rule], "banking_timezone": "UTC"}
		with (
			patch(
				f"{MODULE}.get", side_effect=lambda company, field, default=None: settings.get(field, default)
			),
			patch("frappe.db.exists", return_value=True),
		):
			self.assertEqual(blocked_rule("company", "bank", "NEFT"), rule)
			rule["allow_holiday_payment"] = 1
			self.assertIsNone(blocked_rule("company", "bank", "NEFT"))
