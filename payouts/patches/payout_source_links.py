import frappe

from payouts.payouts.sources import preserve_existing_sources, sync


def execute():
	frappe.reload_doc("payouts", "doctype", "payout_source")
	preserve_existing_sources()
	sync()
