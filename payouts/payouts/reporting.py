from math import isfinite

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime


def companies(company=None):
	frappe.has_permission("Payment Order", "read", throw=True)
	if company:
		frappe.get_doc("Company", company).check_permission("read")
		return [company]
	return frappe.get_list("Company", pluck="name", limit_page_length=0)


def rows(filters=None, *, attempts=False, pending=False):
	filters = frappe._dict(filters or {})
	allowed = companies(filters.company)
	if not allowed:
		return []
	conditions = ["p.company in %(companies)s", "p.docstatus < 2"]
	values = {"companies": allowed}
	for field, expression in {
		"source": "p.aub_payout_source",
		"status": "a.status" if attempts else "s.payment_status",
		"mode_of_transfer": "s.mode_of_transfer",
		"payment_order": "p.name",
		"failure_kind": "a.failure_kind",
	}.items():
		if field == "failure_kind" and not attempts:
			continue
		if filters.get(field):
			conditions.append(f"{expression} = %({field})s")
			values[field] = filters[field]
	date_field = "date(a.started_at)" if attempts else "p.posting_date"
	for field, operator in (("from_date", ">="), ("to_date", "<=")):
		if filters.get(field):
			conditions.append(f"{date_field} {operator} %({field})s")
			values[field] = getdate(filters[field])
	if filters.from_date and filters.to_date and getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date must not be after To Date."))
	if pending:
		conditions.append("s.payment_status in ('Failed', 'Rejected', 'Initiated', 'Pending', 'On Hold')")
		if filters.get("pending_hours") not in (None, ""):
			try:
				hours = float(filters.pending_hours)
			except (TypeError, ValueError):
				frappe.throw(_("Pending hours must be a non-negative number."))
			if hours < 0 or not isfinite(hours):
				frappe.throw(_("Pending hours must be a non-negative number."))
			conditions.append(
				"timestampdiff(second, coalesce((select max(x.started_at) from `tabPayout Attempt` x where x.parent=p.name and x.summary_row=s.name), p.creation), %(now)s) >= %(seconds)s"
			)
			values.update(now=now_datetime(), seconds=hours * 3600)
	join = (
		"inner join `tabPayout Attempt` a on a.parent=p.name and a.summary_row=s.name and a.parenttype='Payment Order'"
		if attempts
		else ""
	)
	extra = (
		", a.bank_reference, a.started_at, a.completed_at, a.status as attempt_status, a.failure_kind, a.is_retry, a.retry_rule"
		if attempts
		else ""
	)
	return frappe.db.sql(
		f"""select p.name as payment_order, p.company, c.default_currency as currency,
	p.posting_date, p.aub_payout_source as source, p.aub_banking_status as banking_status,
	p.aub_next_retry_at as next_retry_at, p.aub_next_open_at as next_open_at,
	s.name as row_id, s.party_type, s.party, s.amount, s.mode_of_transfer,
	s.payment_status as status, s.reference_number as utr,
	(select count(*) from `tabPayout Attempt` x where x.parent=p.name and x.summary_row=s.name) as attempt_count
	{extra} from `tabPayment Order` p
	inner join `tabCompany` c on c.name=p.company
	inner join `tabPayment Order Summary` s on s.parent=p.name and s.parenttype='Payment Order'
	{join} where {" and ".join(conditions)} order by p.posting_date desc, p.name, s.idx""",
		values,
		as_dict=True,
	)


def columns(*, attempts=False, pending=False):
	fields = [
		("payment_order", "Payment Order", "Link", "Payment Order"),
		("company", "Company", "Link", "Company"),
		("posting_date", "Posting Date", "Date", None),
		("source", "Source", "Link", "Payout Source"),
		("party", "Party", "Data", None),
		("amount", "Amount", "Currency", "currency"),
		("currency", "Currency", "Link", "Currency"),
		("mode_of_transfer", "Mode of Transfer", "Link", "Mode of Transfer"),
		("status", "Status", "Data", None),
		("utr", "UTR", "Data", None),
		("attempt_count", "Attempts", "Int", None),
	]
	if pending:
		fields += [
			("banking_status", "Window / Banking Status", "Data", None),
			("next_retry_at", "Next Retry", "Datetime", None),
			("next_open_at", "Next Window", "Datetime", None),
		]
	if attempts:
		fields += [
			("bank_reference", "Bank Reference", "Data", None),
			("retry_rule", "Retry Rule", "Data", None),
			("started_at", "Started At", "Datetime", None),
			("completed_at", "Completed At", "Datetime", None),
			("attempt_status", "Attempt Status", "Data", None),
			("failure_kind", "Failure Kind", "Data", None),
			("is_retry", "Retry", "Check", None),
		]
	return [
		dict(fieldname=field, label=_(label), fieldtype=kind, options=options, width=150)
		for field, label, kind, options in fields
	]
