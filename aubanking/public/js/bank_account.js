frappe.ui.form.on("Bank Account", {
	refresh(frm) {
		if (
			frm.is_new() ||
			!frm.has_perm("write") ||
			!frappe.user_roles.some((role) =>
				["Bank Payout Maker", "Bank Payout Approver"].includes(role)
			)
		)
			return;
		frm.add_custom_button(__("Verify"), async () => {
			const response = await frappe.call({
				method: "aubanking.api.accounts.verify",
				args: { bank_account: frm.doc.name },
				freeze: true,
			});
			if (response.message.method === "manual")
				frappe.msgprint(
					__(
						"This connector has no account inquiry. A Bank Payout Approver must verify the account manually."
					)
				);
			await frm.reload_doc();
		});
	},
});
