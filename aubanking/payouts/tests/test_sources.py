from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.patches.payout_source_links import execute
from aubanking.payouts import sources
from aubanking.payouts.payment_order import emit_status_changes


class TestSources(IntegrationTestCase):
	def test_optional_consumers_receive_status_and_closure(self):
		for code in ("Salary", "Refund"):
			handler = Mock()
			hooks = frappe.get_hooks
			attrs = frappe.get_attr
			with (
				patch(
					"frappe.get_hooks",
					side_effect=lambda name=None, *args, **kwargs: {code: ["test.source"]}
					if name == "aubanking_payout_sources"
					else hooks(name, *args, **kwargs),
				),
				patch(
					"frappe.get_attr",
					side_effect=lambda path: (lambda: handler) if path == "test.source" else attrs(path),
				),
			):
				sources.sync()
				self.assertTrue(frappe.db.exists("Payout Source", code))
				order = frappe._dict(
					name="order",
					aub_payout_source=code,
					summary=[frappe._dict(name="row", payment_status="Processed")],
				)
				emit_status_changes(order, {"row": "Initiated"})
				emit_status_changes(order, {"row": "Processed"})
				handler.on_status.assert_called_once_with("order", "row", "Initiated", "Processed")
				handler.on_order_closed.assert_called_once_with("order")

	def test_existing_order_source_survives_pre_sync_patch(self):
		self.addCleanup(frappe.db.rollback)
		code = "_Test Legacy " + frappe.generate_hash(length=8)
		order = frappe.get_doc({"doctype": "Payment Order", "name": code, "aub_payout_source": code})
		order.db_insert()
		field = frappe.db.get_value(
			"Custom Field", {"dt": "Payment Order", "fieldname": "aub_payout_source"}, "name"
		)
		frappe.db.set_value("Custom Field", field, {"fieldtype": "Data", "options": None})
		frappe.clear_cache(doctype="Payment Order")
		self.addCleanup(frappe.clear_cache, doctype="Payment Order")
		execute()
		execute()
		self.assertEqual(frappe.db.count("Payout Source", {"name": code}), 1)
		self.assertEqual(order.reload().aub_payout_source, code)
		self.assertEqual(
			frappe.get_meta("Payment Order").get_field("aub_payout_source").options, "Payout Source"
		)

	def test_conflicting_handlers_are_rejected(self):
		with patch("frappe.get_hooks", return_value={"Salary": ["one.Handler", "two.Handler"]}):
			with self.assertRaisesRegex(frappe.ValidationError, "conflicting"):
				sources.registry()

	def test_vendor_is_synced_without_optional_apps(self):
		hooks = frappe.get_hooks
		with patch(
			"frappe.get_hooks",
			side_effect=lambda name=None, *args, **kwargs: {"Vendor": []}
			if name == "aubanking_payout_sources"
			else hooks(name, *args, **kwargs),
		):
			sources.sync()
			self.assertTrue(frappe.db.exists("Payout Source", "Vendor"))
			self.assertIsNone(sources.registry()["Vendor"])
