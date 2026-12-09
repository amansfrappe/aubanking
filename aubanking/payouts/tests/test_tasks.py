from datetime import datetime, timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking import api
from aubanking.payouts import tasks
from aubanking.payouts.tests import test_service as fixtures


class TestTasks(IntegrationTestCase):
	setUp = fixtures.TestPayouts.setUp
	user = fixtures.TestPayouts.user
	response = fixtures.TestPayouts.response
	current_reference = fixtures.TestPayouts.current_reference

	def test_after_cutoff_queues_then_dispatches_next_window_once(self):
		frappe.set_user("Administrator")
		settings = frappe.get_doc("Banking Company Settings", self.company)
		settings.update(
			{
				"validate_cutoff": "Yes",
				"banking_timezone": "UTC",
				"cutoff_rules": [{"enabled": 1, "start_time": "09:00", "cutoff_time": "17:00"}],
			}
		)
		settings.save()
		frappe.set_user(self.checker)
		with (
			patch("aubanking.payouts.window.now_datetime", return_value=datetime(2026, 1, 1, 18)),
			patch("aubanking.payouts.window.get_system_timezone", return_value="UTC"),
			patch(f"{fixtures.UPSTREAM}.request.post") as post,
		):
			result = api.release_payout(self.order.name, transfer_mode="Single")
			self.assertEqual(result["banking_status"], "Queued")
			post.assert_not_called()
		self.assertEqual(self.order.reload().aub_next_open_at, datetime(2026, 1, 2, 9))
		with (
			patch("aubanking.payouts.window.now_datetime", return_value=datetime(2026, 1, 2, 10)),
			patch("aubanking.payouts.window.get_system_timezone", return_value="UTC"),
			patch("aubanking.payouts.tasks.now_datetime", return_value=datetime(2026, 1, 2, 10)),
			patch(f"{fixtures.UPSTREAM}.request.post", return_value=self.response()) as post,
		):
			tasks.dispatch(self.order.name)
			tasks.dispatch(self.order.name)
			self.assertEqual(post.call_count, 1)
		self.assertEqual(self.order.reload().aub_banking_status, "Released")

	def test_scheduler_sends_only_due_authorized_retry(self):
		frappe.set_user("Administrator")
		settings = frappe.get_doc("Banking Company Settings", self.company)
		settings.append(
			"retry_rules", {"max_attempts": "1", "retry_after_minutes": "0", "retry_on_bank_failure": 1}
		)
		settings.save()
		frappe.set_user(self.checker)
		with patch(f"{fixtures.UPSTREAM}.request.post", return_value=self.response()):
			api.release_payout(self.order.name, transfer_mode="Single")
		self.connector.action = "get_payment_status"
		with patch.object(self.connector, "handle_failed_summary"):
			self.connector.verify_response(self.response("Failed", "PROCESSED"), self.order.reload())
		self.assertEqual(self.order.reload().aub_banking_status, "Retry Scheduled")
		with patch("frappe.enqueue") as enqueue:
			tasks.submit_due_retries()
			self.assertTrue(
				any(call.kwargs.get("payment_order") == self.order.name for call in enqueue.call_args_list)
			)
		with patch(f"{fixtures.UPSTREAM}.request.post", return_value=self.response()) as post:
			tasks.dispatch(self.order.name)
			tasks.dispatch(self.order.name)
			self.assertEqual(post.call_count, 1)
		self.assertEqual(len(self.order.reload().aub_attempts), 2)
		self.connector.action = "get_payment_status"
		with patch.object(self.connector, "handle_failed_summary"):
			self.connector.verify_response(self.response("Failed", "PROCESSED"), self.order)
		self.assertIsNone(self.order.reload().aub_next_retry_at)
		with patch(f"{fixtures.UPSTREAM}.request.post") as post:
			tasks.dispatch(self.order.name)
			post.assert_not_called()

	def test_future_window_and_revoked_approver_never_send(self):
		self.order.db_set(
			{
				"aub_banking_status": "Queued",
				"aub_released_by": self.checker,
				"aub_next_open_at": frappe.utils.now_datetime() + timedelta(days=1),
			}
		)
		with patch(f"{fixtures.UPSTREAM}.request.post") as post:
			tasks.dispatch(self.order.name)
			post.assert_not_called()
		self.order.db_set("aub_next_open_at", datetime(2026, 1, 1))
		with (
			patch("aubanking.payouts.payment_order.require_role", side_effect=frappe.PermissionError),
			patch(f"{fixtures.UPSTREAM}.request.post") as post,
		):
			with self.assertRaises(frappe.PermissionError):
				tasks.dispatch(self.order.name)
			post.assert_not_called()
