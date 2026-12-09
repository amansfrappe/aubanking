frappe.query_reports["Payout Attempts"] = {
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
			fieldname: "failure_kind",
			label: "Failure Kind",
			fieldtype: "Select",
			options: "\nTimeout\nConnection Error\nBank Failure",
		},
	],
};
