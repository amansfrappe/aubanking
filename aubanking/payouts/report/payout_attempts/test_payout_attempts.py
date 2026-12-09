import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from aubanking.payouts.report.payout_attempts.payout_attempts import execute
from aubanking.payouts.tests.report_fixture import setup


class TestReport(IntegrationTestCase):
	def setUp(self):
		setup(self)

	def test_rows_currency_and_company_scope(self):
		rows = execute()[1]
		self.assertEqual(len(rows), 3)
		self.assertEqual({row.company for row in rows}, {self.companies[0]})
		self.assertEqual({row.currency for row in rows}, {"INR"})
		with self.assertRaises(frappe.PermissionError):
			execute({"company": self.companies[1]})

	def test_each_filter(self):
		positive = {
			"company": self.companies[0],
			"source": "Vendor",
			"status": "Failed",
			"mode_of_transfer": "NEFT",
			"payment_order": self.companies[0],
			"from_date": today(),
			"to_date": today(),
		}
		self.assertEqual(len(execute(positive)[1]), 1)
		for field, value in {
			"source": "missing",
			"status": "Rejected",
			"mode_of_transfer": "RTGS",
			"payment_order": "missing",
			"from_date": add_days(today(), 1),
			"to_date": add_days(today(), -1),
		}.items():
			with self.subTest(field=field):
				self.assertEqual(execute({field: value})[1], [])

	def test_failure_kind_filter(self):
		self.assertEqual(len(execute({"failure_kind": "Bank Failure"})[1]), 3)
		self.assertEqual(execute({"failure_kind": "Timeout"})[1], [])
