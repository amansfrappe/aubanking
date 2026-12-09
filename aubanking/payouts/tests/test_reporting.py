import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from aubanking.payouts.reporting import rows
from aubanking.payouts.tests.report_fixture import setup


class TestReporting(IntegrationTestCase):
	def test_reversed_date_range(self):
		setup(self)
		with self.assertRaises(frappe.ValidationError):
			rows({"from_date": today(), "to_date": add_days(today(), -1)})
