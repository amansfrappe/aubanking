frappe.ui.form.on("Payment Order", {
	async refresh(frm) {
		if (frm.is_new() || frm.doc.docstatus !== 1) return;
		const access = await frappe.xcall("aubanking.api.payouts.permissions", {
			payment_order: frm.doc.name,
		});
		if (!access.enabled) return;
		for (const label of ["Initiate Payment", "Make Payment", "Get Status"])
			frm.remove_custom_button(__(label));
		const call = async (method, args = {}) => {
			const response = await frappe.call({
				method: `aubanking.api.payouts.${method}`,
				args: { payment_order: frm.doc.name, ...args },
				freeze: true,
			});
			await frm.reload_doc();
			return response.message;
		};
		if (access.can_refresh)
			frm.add_custom_button(__("Refresh Status"), () => call("refresh_status"));
		if (!access.can_release) return;
		if (
			frm.doc.summary.some(
				(row) => row.payment_status === "Pending" && !row.payment_initiated
			)
		) {
			frm.add_custom_button(__("Release to Bank"), () => {
				const dialog = new frappe.ui.Dialog({
					title: __("Release to Bank"),
					fields: [
						{
							fieldname: "transfer_mode",
							label: __("Transfer Mode"),
							fieldtype: "Select",
							options: "Single\nBulk",
							default: access.transfer_mode,
							reqd: 1,
						},
						{ fieldname: "otp", label: __("OTP"), fieldtype: "Password", hidden: 1 },
					],
					primary_action_label: __("Release"),
					async primary_action(values) {
						const result = await call("release", values);
						if (result.otp_required) {
							dialog.set_df_property("otp", "hidden", 0);
							dialog.set_df_property("otp", "reqd", 1);
						} else {
							dialog.hide();
							if (result.blocked_by_window)
								frappe.msgprint(
									__("Release is blocked by the configured payment window.")
								);
						}
					},
				});
				dialog.show();
			});
		}
		if (frm.doc.summary.some((row) => ["Failed", "Rejected"].includes(row.payment_status))) {
			frm.add_custom_button(__("Retry Failed Rows"), () =>
				frappe.prompt(
					{ fieldname: "reason", label: __("Reason"), fieldtype: "Small Text", reqd: 1 },
					(values) => call("retry", values),
					__("Retry Failed Rows"),
					__("Retry")
				)
			);
		}
	},
});
