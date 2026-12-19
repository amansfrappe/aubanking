frappe.query_reports["Failed & Pending Payouts"] = {
	filters: [
		{
			fieldname: "company",
			label: "Company",
			fieldtype: "Link",
			options: "Company",
		},
		{
			fieldname: "source",
			label: "Source",
			fieldtype: "Link",
			options: "Payout Source",
		},
		{
			fieldname: "status",
			label: "Status",
			fieldtype: "Select",
			options: "\nPending\nInitiated\nProcessed\nFailed\nRejected\nOn Hold",
		},
		{
			fieldname: "mode_of_transfer",
			label: "Mode of Transfer",
			fieldtype: "Link",
			options: "Mode of Transfer",
		},
		{
			fieldname: "payment_order",
			label: "Payment Order",
			fieldtype: "Link",
			options: "Payment Order",
		},
		{
			fieldname: "from_date",
			label: "From Date",
			fieldtype: "Date",
		},
		{
			fieldname: "to_date",
			label: "To Date",
			fieldtype: "Date",
		},
		{
			fieldname: "pending_hours",
			label: "Pending more than hours",
			fieldtype: "Float",
		},
	],
};
