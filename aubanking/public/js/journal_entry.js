frappe.ui.form.on("Journal Entry", {
	refresh(frm) {
		if (
			frm.doc.docstatus !== 1 ||
			frm.doc.voucher_type !== "Bank Entry" ||
			!frappe.user_roles.includes("Bank Payout Maker")
		)
			return;
		frm.add_custom_button(__("Create Payment Order"), async () => {
			const response = await frappe.call({
				method: "aubanking.api.payouts.create_from_bank_entry",
				args: { journal_entry: frm.doc.name },
				freeze: true,
			});
			frappe.set_route("Form", "Payment Order", response.message);
		});
	},
});
