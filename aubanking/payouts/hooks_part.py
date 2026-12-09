HOOKS = {
	"aubanking_payout_sources": {"Vendor": []},
	"scheduler_events": {
		"cron": {
			"*/5 * * * *": [
				"aubanking.payouts.tasks.dispatch_queued",
				"aubanking.payouts.tasks.submit_due_retries",
			]
		}
	},
	"doctype_js": {
		"Payment Order": "public/js/payment_order.js",
		"Journal Entry": "public/js/journal_entry.js",
		"Bank Account": "public/js/bank_account.js",
	},
}
