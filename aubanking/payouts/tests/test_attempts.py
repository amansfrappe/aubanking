from datetime import datetime, timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking import api
from aubanking.payouts import attempts
from aubanking.payouts.tests import test_service as fixtures


class TestAttempts(IntegrationTestCase):
	setUp = fixtures.TestPayouts.setUp
	user = fixtures.TestPayouts.user
	response = fixtures.TestPayouts.response
	current_reference = fixtures.TestPayouts.current_reference

	def test_retry_reference_changes_and_old_callback_is_ignored(self):
		with patch(f"{fixtures.UPSTREAM}.request.post", return_value=self.response()):
			api.release_payout(self.order.name, transfer_mode="Single")
		first = self.order.reload().aub_attempts[-1].bank_reference
		self.connector.action = "get_payment_status"
		with patch.object(self.connector, "handle_failed_summary"):
			self.connector.verify_response(self.response("Failed", "PROCESSED"), self.order)
		self.order.reload()
		self.order.aub_attempts[-1].db_set("completed_at", datetime(2026, 1, 1))
		with patch(f"{fixtures.UPSTREAM}.request.post", return_value=self.response()):
			api.retry_payout(self.order.name)
		self.order.reload()
		self.assertNotEqual(first, self.order.aub_attempts[-1].bank_reference)
		self.assertEqual(len(self.order.aub_attempts), 2)
		self.assertEqual(self.order.aub_attempts[-1].is_retry, 1)
		old_response = self.response("Failed", "PROCESSED")
		old_response.json.side_effect = None
		old_response.json.return_value = {
			"message": {"payment_status": "PROCESSED", "summary_details": {first: {"status": "Failed"}}}
		}
		self.connector.action = "get_payment_status"
		self.connector.verify_response(old_response, self.order)
		self.assertEqual(self.order.reload().summary[0].payment_status, "Initiated")

	def test_retry_limit_and_delay(self):
		with patch(f"{fixtures.UPSTREAM}.request.post", return_value=self.response()):
			api.release_payout(self.order.name, transfer_mode="Single")
		self.order.reload()
		row = self.order.summary[0]
		row.db_set("payment_status", "Failed")
		attempt = self.order.aub_attempts[-1]
		attempt.db_set({"status": "Failed", "completed_at": frappe.utils.now_datetime()})
		with self.assertRaisesRegex(frappe.ValidationError, "delay"):
			api.retry_payout(self.order.name)
		with patch.object(attempts, "policy", return_value=frappe._dict(max_attempts=0, delay=15)):
			self.assertFalse(attempts.decision(self.order, row).allowed)
		with patch.object(
			attempts, "policy", return_value=frappe._dict(max_attempts=2, delay=30, retry_on_bank_failure=1)
		):
			result = attempts.decision(self.order, row, "Bank Failure")
			self.assertEqual(result.next_retry_at, attempt.completed_at + timedelta(minutes=30))
			self.assertTrue(result.allowed)

	def test_timeout_is_not_resent_until_bank_confirmation(self):
		from requests.exceptions import Timeout

		with patch(f"{fixtures.UPSTREAM}.request.post", side_effect=Timeout):
			api.release_payout(self.order.name, transfer_mode="Single")
		self.order.reload()
		self.assertEqual(self.order.summary[0].payment_initiated, 1)
		self.assertFalse(attempts.is_retry_allowed(self.order, "Timeout").allowed)
		with patch(f"{fixtures.UPSTREAM}.request.post") as post:
			with self.assertRaises(frappe.ValidationError):
				api.release_payout(self.order.name, transfer_mode="Single")
			post.assert_not_called()

	def test_bulk_retry_renews_batch_and_row_references(self):
		import json
		from unittest.mock import Mock

		from india_banking.india_banking.doctype.india_banking_connector.india_banking_connector import (
			IndiaBankingConnector,
		)

		from aubanking.connector_extensions.india_banking_connector import IndiaBankingConnectorMixin

		del self.connector.get_payload
		payloads = []

		def bank_response(*args, **kwargs):
			payload = json.loads(kwargs["data"])
			payloads.append(payload)
			response = Mock(ok=True)
			response.json.return_value = {
				"message": {
					"payment_status": "ACCEPTED",
					"file_sequence_number": "sequence",
					"summary_details": {
						row["name"]: {"payment_status": "Accepted"} for row in payload["doc"]["summary"]
					},
				}
			}
			return response

		original_get_value = frappe.db.get_value

		def get_value(doctype, *args, **kwargs):
			return 1 if doctype == "Connector Map" else original_get_value(doctype, *args, **kwargs)

		with (
			patch.object(fixtures.Connector, "get_payload", IndiaBankingConnectorMixin.get_payload),
			patch.object(
				IndiaBankingConnector,
				"get_payload",
				side_effect=lambda order, action=None, otp=None: frappe._dict(
					doc=order.as_dict(convert_dates_to_str=True), bulk_transaction=1
				),
			),
			patch("frappe.db.get_value", side_effect=get_value),
			patch(f"{fixtures.UPSTREAM}.request.post", side_effect=bank_response),
		):
			api.release_payout(self.order.name, transfer_mode="Bulk")
			self.order.reload()
			self.order.summary[0].db_set("payment_status", "Failed")
			self.order.aub_attempts[-1].db_set({"status": "Failed", "completed_at": datetime(2026, 1, 1)})
			api.retry_payout(self.order.name)
		self.assertNotEqual(payloads[0]["doc"]["name"], payloads[1]["doc"]["name"])
		self.assertNotEqual(
			payloads[0]["doc"]["summary"][0]["name"], payloads[1]["doc"]["summary"][0]["name"]
		)
		self.assertEqual(self.order.reload().summary[0].name, self.row_name)
		self.assertEqual(self.order.aub_attempts[-1].file_sequence_number, "sequence")
