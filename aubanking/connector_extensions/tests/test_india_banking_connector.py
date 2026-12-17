import json
from datetime import UTC, datetime, timezone
from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase
from india_banking.india_banking.doctype.india_banking_connector.india_banking_connector import (
	IndiaBankingConnector,
)

from aubanking.connector_extensions.india_banking_connector import IndiaBankingConnectorMixin
from aubanking.payouts.window import check_payment_window

MODULE = "aubanking.connector_extensions.india_banking_connector"
UPSTREAM = "india_banking.india_banking.doctype.india_banking_connector.india_banking_connector"


class Connector(IndiaBankingConnectorMixin, IndiaBankingConnector):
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
		begin = patch(f"{MODULE}.attempts.begin")
		begin.start()
		self.addCleanup(begin.stop)

	def test_window_blocks_before_http(self):
		with (
			patch(f"{MODULE}.queue_if_closed", return_value={"blocked_by_window": True, "queued": True}),
			patch(f"{UPSTREAM}.request.post") as post,
		):
			result = self.connector.make_post_request(self.order, action="initiate_payment")
		self.assertTrue(result["blocked_by_window"])
		post.assert_not_called()
		self.assertTrue(result["queued"])

	def test_runtime_bulk_and_single_payloads(self):
		for mode in ("Bulk", "Single"):
			with (
				self.subTest(mode=mode),
				patch(f"{MODULE}.queue_if_closed", return_value=None),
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
			patch(f"{MODULE}.queue_if_closed", return_value=None),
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

	def test_statement_failure_is_returned_by_public_connector_call(self):
		failure = frappe._dict(server_status="Failed", message="Gateway denied", bank_statements=[])
		with (
			patch.object(IndiaBankingConnector, "get_response_details", return_value=failure),
			patch.object(
				IndiaBankingConnector,
				"get_bank_statement",
				lambda connector, *args, **kwargs: connector.get_response_details(None),
			),
		):
			result = self.connector.get_bank_statement(
				frappe._dict(bank_account_no="123", bank="Example Bank")
			)
		self.assertEqual(result.server_status, "Failed")

	def test_public_statement_api_surfaces_failure(self):
		failure = frappe._dict(server_status="Failed", message="Gateway denied")
		with patch(
			"india_banking.india_banking.doctype.india_banking_connector.india_banking_connector.get_bank_statement",
			return_value=failure,
		):
			from aubanking.api import get_bank_statement

			result = get_bank_statement("bank")
		self.assertEqual(result, failure)

	def test_public_rpc_dispatches_override_and_surfaces_failure(self):
		failure = frappe._dict(server_status="Failed", message="Gateway denied")
		with (
			patch(
				"india_banking.india_banking.doctype.india_banking_connector.india_banking_connector.get_bank_statement",
				return_value=failure,
			),
			patch("aubanking.api.frappe.msgprint") as msgprint,
		):
			from frappe.handler import execute_cmd

			self.assertIn(frappe.get_attr("aubanking.api.get_bank_statement"), frappe.whitelisted)
			with (
				patch.object(frappe.local, "request", frappe._dict(method="POST"), create=True),
				patch.object(frappe.local, "form_dict", frappe._dict(bank_account_name="bank"), create=True),
			):
				result = execute_cmd(
					"india_banking.india_banking.doctype.india_banking_connector.india_banking_connector.get_bank_statement"
				)
		self.assertEqual(result, failure)
		msgprint.assert_called_once_with("Gateway denied", indicator="red")

	def test_public_statement_api_surfaces_http_failure(self):
		failure = frappe._dict(status="Request Failure", message="HTTP 502")
		with (
			patch("aubanking.api.frappe.msgprint") as msgprint,
			patch(
				"india_banking.india_banking.doctype.india_banking_connector.india_banking_connector.get_bank_statement",
				return_value=failure,
			),
		):
			from aubanking.api import get_bank_statement

			result = get_bank_statement("bank")
		self.assertEqual(result.status, "Request Failure")
		msgprint.assert_called_once_with("HTTP 502", indicator="red")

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
			"aubanking.payouts.window.get",
			side_effect=lambda company, field, default=None: settings.get(field, default),
		):
			self.assertFalse(
				check_payment_window(
					"company", "Example Bank", "NEFT", datetime(2026, 1, 1, 0, tzinfo=UTC)
				).allowed
			)
			self.assertTrue(
				check_payment_window(
					"company", "Example Bank", "NEFT", datetime(2026, 1, 1, 5, tzinfo=UTC)
				).allowed
			)
			self.assertTrue(
				check_payment_window(
					"company", "Example Bank", "RTGS", datetime(2026, 1, 1, 0, tzinfo=UTC)
				).allowed
			)

	def test_background_single_never_sends_bulk_payload(self):
		self.connector.bulk_transaction = 1
		self.connector.action = "initiate_payment"
		with (
			patch(f"{MODULE}.queue_if_closed", return_value=None),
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
			patch(f"{MODULE}.queue_if_closed") as window,
		):
			self.assertEqual(
				self.connector.make_post_request(self.order, action="initiate_payment"), "unchanged"
			)
		upstream.assert_called_once()
		window.assert_not_called()

	def test_transport_failure_restores_runtime_mode(self):
		with (
			patch(f"{MODULE}.queue_if_closed", return_value=None),
			patch("frappe.db.get_value", return_value=1),
			patch(f"{UPSTREAM}.request.post", side_effect=TimeoutError),
		):
			with self.assertRaises(TimeoutError):
				self.connector.make_post_request(self.order, action="initiate_payment")
		self.assertEqual(self.connector.bulk_transaction, 0)

	def test_unsupported_bulk_never_calls_bank(self):
		with (
			patch(f"{MODULE}.queue_if_closed", return_value=None),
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
				"aubanking.payouts.window.get",
				side_effect=lambda company, field, default=None: settings.get(field, default),
			),
			patch("frappe.get_all", return_value=[frappe._dict(holiday_date=datetime(2026, 1, 1).date())]),
		):
			self.assertFalse(
				check_payment_window("company", "bank", "NEFT", datetime(2026, 1, 1, tzinfo=UTC)).allowed
			)
			rule["allow_holiday_payment"] = 1
			self.assertTrue(
				check_payment_window("company", "bank", "NEFT", datetime(2026, 1, 1, tzinfo=UTC)).allowed
			)
