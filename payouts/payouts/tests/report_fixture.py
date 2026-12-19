import frappe
from frappe.utils import now_datetime, today


def setup(case):
	case.addCleanup(frappe.db.rollback)
	case.addCleanup(frappe.set_user, frappe.session.user)
	case.suffix = frappe.generate_hash(length=8)
	case.companies = []
	for n in range(2):
		name = f"_Test Report {n} {case.suffix}"
		frappe.get_doc(
			{
				"doctype": "Company",
				"name": name,
				"company_name": name,
				"abbr": str(n) + case.suffix,
				"country": "India",
				"default_currency": "INR",
			}
		).db_insert()
		case.companies.append(name)
		order = frappe.get_doc(
			{
				"doctype": "Payment Order",
				"name": name,
				"company": name,
				"docstatus": 1,
				"posting_date": today(),
				"aub_payout_source": "Vendor",
				"aub_banking_status": "Queued",
			}
		)
		order.db_insert()
		for status, amount in (("Pending", 10), ("Failed", 20), ("Processed", 30)):
			row = order.append(
				"summary",
				{
					"payment_status": status,
					"amount": amount,
					"mode_of_transfer": "NEFT",
					"payment_date": today(),
					"reference_number": "UTR",
				},
			)
			row.db_insert()
			attempt = order.append(
				"aub_attempts",
				{
					"summary_row": row.name,
					"status": status,
					"started_at": now_datetime(),
					"completed_at": now_datetime(),
					"failure_kind": "Bank Failure",
					"bank_reference": frappe.generate_hash(length=10),
				},
			)
			attempt.db_insert()
	case.user = f"report-{case.suffix}@example.com"
	frappe.get_doc(
		{
			"doctype": "User",
			"email": case.user,
			"first_name": "Report",
			"send_welcome_email": 0,
			"roles": [{"role": "Bank Payout Approver"}],
		}
	).insert()
	frappe.get_doc(
		{
			"doctype": "User Permission",
			"user": case.user,
			"allow": "Company",
			"for_value": case.companies[0],
			"apply_to_all_doctypes": 1,
		}
	).insert()
	frappe.set_user(case.user)
