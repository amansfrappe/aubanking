import frappe
from frappe.tests import IntegrationTestCase

from aubanking.payouts import cards
from aubanking.payouts.tests.report_fixture import setup


class TestCards(IntegrationTestCase):
	def setUp(self):
		setup(self)

	def test_values_and_scope(self):
		self.assertEqual(cards.pending_release(self.companies[0])["value"], 1)
		self.assertEqual(cards.failed_today(self.companies[0])["value"], 1)
		self.assertEqual(cards.paid_this_month(self.companies[0])["value"], 30)
		result = cards.paid_this_month(filters=frappe.as_json({"company": self.companies[0]}))
		self.assertEqual(result["value"], 30)
		self.assertEqual(result["options"], "INR")
		self.assertEqual(cards.pending_release()["value"], 1)
		for method in (cards.pending_release, cards.failed_today, cards.paid_this_month):
			with self.assertRaises(frappe.PermissionError):
				method(self.companies[1])
