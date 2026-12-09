"""Payment Order policy layered on the fork, without replacing its accounting."""

import frappe
from frappe import _

from aubanking.api import is_enabled
from aubanking.au_banking_setup.settings import get
from aubanking.payouts import sources


def require_role(*roles):
	if frappe.session.user == "Guest" or not set(roles).intersection(frappe.get_roles()):
		frappe.throw(_("Not permitted to perform this banking action."), frappe.PermissionError)


def check_company(company):
	frappe.get_doc("Company", company).check_permission("read")
	if not is_enabled(company):
		frappe.throw(_("Banking is not enabled for this Company."))
	if frappe.get_cached_value("Company", company, "is_group"):
		frappe.throw(_("Payouts require a leaf Company."))


def check_release(order, *, background=False):
	if order.docstatus != 1:
		frappe.throw(_("Submit the Payment Order before releasing it."))
	check_company(order.company)
	if (
		background
		and order.get("enqueue_status") in ("Queued", "In Progress")
		and order.get("aub_released_by")
	):
		user = order.aub_released_by
	else:
		order.check_permission("write")
		require_role(get(order.company, "release_role", "Bank Payout Approver"))
		user = frappe.session.user
	if get(order.company, "maker_checker", True) and user in (order.owner, order.get("aub_created_by_maker")):
		frappe.throw(
			_("The creator or submitter cannot release their own Payment Order."), frappe.PermissionError
		)


def validate_bank_account(account, company, party_type=None, party=None):
	account.check_permission("read")
	if account.disabled or not account.bank_account_no or not account.branch_code or not account.account_name:
		frappe.throw(_("Bank Account {0} is disabled or incomplete.").format(account.name))
	currency = frappe.get_cached_value("Company", company, "default_currency")
	if account.get("currency") != currency:
		frappe.throw(_("Bank Account currency must match the Company currency."))
	if party:
		if account.is_company_account or (account.party_type, account.party) != (party_type, party):
			frappe.throw(_("The beneficiary Bank Account does not belong to the payout party."))
		if account.company and account.company != company:
			frappe.throw(_("The beneficiary Bank Account belongs to another Company."))
	else:
		if not account.is_company_account or account.company != company or not account.account:
			frappe.throw(_("Select the Company's own Bank Account with an accounting ledger."))
	if (
		frappe.db.get_single_value("India Banking Settings", "enable_bank_account_workflow")
		and account.get("workflow_state") != "Approved"
	):
		frappe.throw(_("Bank Account must be approved."))


class AUPaymentOrder:
	def validate(self):
		if is_enabled(self.company):
			if not self.aub_payout_source:
				self.aub_payout_source = "Vendor"
			check_company(self.company)
			validate_bank_account(frappe.get_doc("Bank Account", self.company_bank_account), self.company)
			for row in self.summary:
				validate_bank_account(
					frappe.get_doc("Bank Account", row.bank_account), self.company, row.party_type, row.party
				)
			if self.is_new():
				self.aub_created_by_maker = None
				self.aub_released_by = None
			else:
				old = self.get_doc_before_save()
				for field in ("aub_created_by_maker", "aub_released_by"):
					if old and self.get(field) != old.get(field):
						frappe.throw(_("Banking approval identity cannot be edited."), frappe.PermissionError)
		elif self.get("aub_payout_source"):
			check_company(self.company)
		super().validate()

	def before_submit(self):
		if is_enabled(self.company):
			require_role("Bank Payout Maker")
			self.aub_created_by_maker = frappe.session.user
		super().before_submit()


def emit_status_changes(order, old):
	changes = []
	for row in order.summary:
		previous = old.get(row.name)
		if previous is not None and previous != row.payment_status:
			changes.append((row.name, previous, row.payment_status))
			for handler in frappe.get_hooks("aubanking_payout_status_changed"):
				frappe.get_attr(handler)(order.name, row.name, previous, row.payment_status)
	sources.notify(order, changes)
