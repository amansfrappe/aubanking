import frappe
from frappe.utils import get_first_day, get_last_day, today

from aubanking.payouts.reporting import companies


def _value(kind, company=None):
	if isinstance(company, dict):
		company = company.get("company")
	allowed = companies(company)
	if kind == "paid" and not company:
		company = frappe.defaults.get_user_default("Company")
		if not company:
			return {"value": None, "fieldtype": "Currency", "route": ["query-report", "Payout Register"]}
		allowed = companies(company)
	if not allowed:
		return {"value": 0, "fieldtype": "Int"}
	values = {
		"companies": allowed,
		"today": today(),
		"start": get_first_day(today()),
		"end": get_last_day(today()),
	}
	conditions = {
		"pending": "p.aub_banking_status in ('Draft', 'Queued', 'Blocked by Window')",
		"failed": "s.payment_status in ('Failed', 'Rejected') and date(coalesce((select max(a.completed_at) from `tabPayout Attempt` a where a.parent=p.name and a.summary_row=s.name), s.modified))=%(today)s",
		"paid": "s.payment_status='Processed' and date(coalesce((select max(a.completed_at) from `tabPayout Attempt` a where a.parent=p.name and a.summary_row=s.name and a.status='Processed'), s.payment_date)) between %(start)s and %(end)s",
	}
	aggregate = (
		"count(distinct p.name)"
		if kind == "pending"
		else "coalesce(sum(s.amount),0)"
		if kind == "paid"
		else "count(*)"
	)
	value = frappe.db.sql(
		f"""select {aggregate} from `tabPayment Order` p inner join `tabPayment Order Summary` s on s.parent=p.name and s.parenttype='Payment Order' where p.docstatus=1 and p.company in %(companies)s and {conditions[kind]}""",
		values,
	)[0][0]
	return {
		"value": value,
		"fieldtype": "Currency" if kind == "paid" else "Int",
		"options": frappe.get_cached_value("Company", company, "default_currency") if company else None,
		"route": ["query-report", "Payout Register"],
		"route_options": {"company": company} if company else {},
	}


@frappe.whitelist()
def pending_release(company=None, filters=None):
	return _value("pending", frappe.parse_json(filters) if filters else company)


@frappe.whitelist()
def failed_today(company=None, filters=None):
	return _value("failed", frappe.parse_json(filters) if filters else company)


@frappe.whitelist()
def paid_this_month(company=None, filters=None):
	return _value("paid", frappe.parse_json(filters) if filters else company)
