"""Company-scoped working windows, adapted from the MIT banking services."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import get_datetime, get_system_timezone, get_time, now_datetime

from aubanking.au_banking_setup.settings import get


def matching_rule(company, field, bank, mode):
	rows = get(company, field, ()) or ()
	for wanted_bank in (bank, None):
		for wanted_mode in (mode, None):
			for row in rows:
				if field == "cutoff_rules" and not row.get("enabled"):
					continue
				if (row.get("bank") or None) == wanted_bank and (
					row.get("transfer_mode") or None
				) == wanted_mode:
					return row
	return None


def check_payment_window(company, bank, transfer_mode, at=None):
	result = frappe._dict(allowed=True, code=None, reason=None, next_open_at=None, rule=None)
	if not get(company, "validate_cutoff", True):
		return result
	rule = matching_rule(company, "cutoff_rules", bank, transfer_mode)
	if rule is None:
		return result
	result.rule = rule.get("name")
	system_zone = ZoneInfo(get_system_timezone())
	zone = ZoneInfo(get(company, "banking_timezone") or get_system_timezone())
	moment = get_datetime(at) if at is not None else now_datetime()
	if moment.tzinfo is None:
		moment = moment.replace(tzinfo=system_zone)
	local = moment.astimezone(zone)
	start = get_time(rule.get("start_time")) if rule.get("start_time") else time.min
	end = get_time(rule.get("cutoff_time")) if rule.get("cutoff_time") else time.max
	if start > end:
		frappe.throw("Bank window start must not be after its cut-off.")
	holiday_list = rule.get("holiday_list") or get(company, "bank_holiday_list")
	holidays = set()
	if holiday_list and not (
		rule.get("allow_holiday_payment") or get(company, "allow_holiday_payments", False)
	):
		holidays = {
			row.holiday_date
			for row in frappe.get_all(
				"Holiday",
				filters={"parent": holiday_list, "holiday_date": [">=", local.date()]},
				fields=["holiday_date"],
			)
		}
	clock = local.time().replace(tzinfo=None)
	if local.date() in holidays:
		result.code, result.reason = "Holiday", "The bank holiday calendar blocks payments today."
	elif clock < start:
		result.code, result.reason = "Before Start", "The bank payment window has not opened."
	elif clock > end:
		result.code, result.reason = "Cut-off", "The bank payment cut-off has passed."
	else:
		return result
	day = local.date() + timedelta(days=int(clock > end))
	while day in holidays:
		day += timedelta(days=1)
	result.allowed = False
	result.next_open_at = datetime.combine(day, start, zone).astimezone(system_zone).replace(tzinfo=None)
	return result


def queue_if_closed(order, bank, rows):
	windows = [check_payment_window(order.company, bank, row.mode_of_transfer) for row in rows]
	blocked = [window for window in windows if not window.allowed]
	if not blocked:
		return None
	window = max(blocked, key=lambda window: window.next_open_at)
	order.db_set(
		{
			"aub_banking_status": "Queued",
			"aub_next_open_at": window.next_open_at,
			"aub_cutoff_rule": window.rule,
			"aub_window_checked_at": now_datetime(),
		},
		update_modified=False,
	)
	for handler in frappe.get_hooks("aubanking_window_blocked"):
		frappe.get_attr(handler)(order.name, window)
	return {"blocked_by_window": True, "queued": True, **window}
