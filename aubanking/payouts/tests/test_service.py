import json
from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking import api
from aubanking.api import payouts
from aubanking.connector_extensions.tests.test_india_banking_connector import UPSTREAM, Connector
from aubanking.payouts import accounts, creation, payment_order, service


class TestPayouts(IntegrationTestCase):
	def setUp(self):
		IntegrationTestCase.setUp(self)
		self.addCleanup(frappe.db.rollback)
		self.addCleanup(frappe.set_user, frappe.session.user)
		self.suffix = frappe.generate_hash(length=8)
		self.maker = self.user("maker", ["Bank Payout Maker", "Bank Payout Approver"])
		self.checker = self.user("checker", ["Bank Payout Approver"])
		self.submitter = self.user("submitter", ["Bank Payout Maker", "Bank Payout Approver"])
		self.company = "_Test Payout " + self.suffix
		company = frappe.get_doc(
			{
				"doctype": "Company",
				"name": self.company,
				"company_name": self.company,
				"abbr": self.suffix,
				"country": "India",
				"default_currency": "INR",
				"is_group": 0,
			}
		)
		company.db_insert()
		frappe.get_doc(
			{
				"doctype": "Banking Company Settings",
				"company": self.company,
				"enabled": "Yes",
				"validate_cutoff": "No",
				"maker_checker": "Yes",
				"default_transfer_mode": "Single",
			}
		).insert()
		self.order = frappe.get_doc(
			{
				"doctype": "Payment Order",
				"name": "_Test PO " + self.suffix,
				"company": self.company,
				"company_bank_account": "_Test Bank",
				"owner": self.maker,
				"docstatus": 1,
				"aub_created_by_maker": self.submitter,
				"aub_transfer_mode": "Single",
				"aub_banking_status": "Draft",
			}
		)
		self.order.db_insert()
		self.order.db_set("owner", self.maker)
		row = self.order.append(
			"summary",
			{
				"name": "_Test Row " + self.suffix,
				"party_type": "Supplier",
				"party": "_Test Supplier",
				"bank_account": "_Test Party Bank",
				"amount": 10,
				"payment_status": "Pending",
				"payment_initiated": 0,
				"mode_of_transfer": "NEFT",
			},
		)
		row.db_insert()
		self.row_name = row.name
		self.connector = Connector(
			{
				"doctype": "India Banking Connector",
				"bank": "Example Bank",
				"company": self.company,
				"bulk_transaction": 0,
				"url": "https://bank.invalid",
				"allow_special_characters_in_account_names": 1,
			}
		)
		self.connector.get_payload = lambda order, action=None, otp=None: frappe._dict(
			doc=order.as_dict(convert_dates_to_str=True), bulk_transaction=self.connector.bulk_transaction
		)
		for target, kwargs in [
			(f"{UPSTREAM}.get_bank_connector", {"return_value": self.connector}),
			(f"{UPSTREAM}.create_api_log", {}),
			(f"{UPSTREAM}.get_bank_address_details", {"return_value": {}}),
		]:
			mock = patch(target, **kwargs)
			mock.start()
			self.addCleanup(mock.stop)
		frappe.set_user(self.checker)

	def user(self, label, roles):
		email = f"{label}-{self.suffix}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": label,
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert()
		return email

	def current_reference(self):
		attempts = frappe.get_doc("Payment Order", self.order.name).get("aub_attempts")
		return attempts[-1].bank_reference if attempts else self.row_name

	def response(self, status="Accepted", action="ACCEPTED"):
		response = Mock(ok=True)
		response.json.side_effect = lambda: {
			"message": {
				"payment_status": action,
				"summary_details": {
					self.current_reference(): {
						"payment_status": status,
						"status": status,
						"utr_number": "UTR-example",
						"message": "accepted",
					}
				},
			}
		}
		return response

	def test_creator_and_submitter_cannot_release(self):
		for user in (self.maker, self.submitter):
			frappe.set_user(user)
			with self.subTest(user=user), patch(f"{UPSTREAM}.request.post") as post:
				with self.assertRaises(frappe.PermissionError):
					api.release_payout(self.order.name, transfer_mode="Single")
				post.assert_not_called()

	def test_release_refresh_and_hook_once_per_transition(self):
		hook = Mock()
		original = frappe.get_hooks
		original_attr = frappe.get_attr
		with (
			patch(
				"frappe.get_hooks",
				side_effect=lambda name=None, *args, **kwargs: ["test.handler"]
				if name == "aubanking_payout_status_changed"
				else original(name, *args, **kwargs),
			),
			patch(
				"frappe.get_attr",
				side_effect=lambda name: hook if name == "test.handler" else original_attr(name),
			),
			patch(f"{UPSTREAM}.request.post", return_value=self.response()) as post,
		):
			result = api.release_payout(self.order.name, transfer_mode="Single")
			self.assertEqual(result["banking_status"], "Released")
			self.assertEqual(
				json.loads(post.call_args.kwargs["data"])["name"],
				frappe.get_doc("Payment Order", self.order.name).aub_attempts[-1].bank_reference,
			)
			hook.assert_called_once_with(self.order.name, self.row_name, "Pending", "Initiated")
			post.return_value = self.response("Processed", "PROCESSED")
			api.refresh_payout_status(self.order.name)
			self.connector.verify_response(
				post.return_value, frappe.get_doc("Payment Order", self.order.name)
			)
			self.assertEqual(hook.call_count, 2)
			hook.assert_called_with(self.order.name, self.row_name, "Initiated", "Processed")
		self.assertEqual(frappe.db.get_value("Payment Order", self.order.name, "aub_banking_status"), "Paid")

	def test_fork_direct_release_enforces_checker(self):
		frappe.set_user(self.maker)
		with patch(f"{UPSTREAM}.request.post") as post:
			with self.assertRaises(frappe.PermissionError):
				service.fork.make_payment(self.order.name)
			post.assert_not_called()

	def test_background_cannot_initiate_without_approval(self):
		frappe.set_user(self.maker)
		self.connector.action = "initiate_payment"
		with patch(f"{UPSTREAM}.request.post") as post:
			with self.assertRaises(frappe.PermissionError):
				self.connector.make_single_request(self.order, self.order.summary[0])
			post.assert_not_called()

	def test_retry_refuses_unresolved_rows(self):
		for status in ("Initiated", "Processed", "Pending", "On Hold"):
			frappe.db.set_value("Payment Order Summary", self.row_name, "payment_status", status)
			with self.subTest(status=status), patch(f"{UPSTREAM}.request.post") as post:
				with self.assertRaises(frappe.ValidationError):
					api.retry_payout(self.order.name, rows=[self.row_name])
				post.assert_not_called()

	def test_retry_failed_row_keeps_order(self):
		frappe.db.set_value(
			"Payment Order Summary", self.row_name, {"payment_status": "Failed", "payment_initiated": 1}
		)
		with patch(f"{UPSTREAM}.request.post", return_value=self.response()):
			result = api.retry_payout(self.order.name, rows=[self.row_name], reason="Bank confirmed failure")
		self.assertEqual(result["payment_order"], self.order.name)
		self.assertEqual(
			frappe.db.get_value("Payment Order Summary", self.row_name, "payment_status"), "Initiated"
		)

	def test_api_role_denials(self):
		frappe.set_user("Guest")
		for call in (
			lambda: payouts.release(self.order.name, "Single"),
			lambda: payouts.refresh_status(self.order.name),
			lambda: payouts.retry(self.order.name),
			lambda: api.create_payment_order(self.company, "bank", [], "Vendor"),
			lambda: api.create_payment_order_from_bank_entry("missing"),
			lambda: api.verify_account("missing"),
		):
			with self.assertRaises(frappe.PermissionError):
				call()

	def test_company_permission_blocks_release(self):
		with (
			patch.object(payment_order, "check_company", side_effect=frappe.PermissionError),
			patch(f"{UPSTREAM}.request.post") as post,
		):
			with self.assertRaises(frappe.PermissionError):
				api.release_payout(self.order.name, transfer_mode="Single")
			post.assert_not_called()

	def test_disabled_company_refuses_public_api(self):
		with (
			patch("aubanking.payouts.payment_order.is_enabled", return_value=False),
			patch(f"{UPSTREAM}.request.post") as post,
		):
			with self.assertRaises(frappe.ValidationError):
				api.release_payout(self.order.name, transfer_mode="Single")
			post.assert_not_called()

	def test_explicit_and_default_beneficiary(self):
		account = Mock(name="Bank Account")
		with (
			patch.object(creation, "validate_bank_account"),
			patch("frappe.get_doc", return_value=account) as doc,
			patch("frappe.db.get_value", return_value="default"),
		):
			creation._party_account(
				{"party_type": "Supplier", "party": "party", "party_bank_account": "explicit"}, self.company
			)
			doc.assert_called_with("Bank Account", "explicit")
			creation._party_account({"party_type": "Supplier", "party": "party"}, self.company)
			doc.assert_called_with("Bank Account", "default")

	def test_account_verification_shape_and_manual_fallback(self):
		account = frappe._dict(
			name="beneficiary",
			company=self.company,
			party_type="Supplier",
			party="party",
			is_company_account=0,
			aub_verified=0,
			aub_name_as_per_bank=None,
			check_permission=Mock(),
			db_set=Mock(),
		)
		with (
			patch("frappe.get_doc", return_value=account),
			patch.object(accounts, "check_company"),
			patch.object(accounts, "validate_bank_account"),
			patch.object(accounts, "get", return_value="Name inquiry"),
			patch("frappe.db.get_value", return_value="company bank"),
			patch.object(accounts, "get_bank_connector", return_value=frappe._dict()),
		):
			self.assertEqual(
				api.verify_account("beneficiary"),
				{"verified": False, "name_as_per_bank": "", "method": "manual"},
			)
			account.db_set.assert_not_called()
			connector = Mock()
			connector.verify_account.return_value = {"verified": True, "name_as_per_bank": "Example Payee"}
			with patch.object(accounts, "get_bank_connector", return_value=connector):
				self.assertEqual(
					api.verify_account("beneficiary"),
					{"verified": True, "name_as_per_bank": "Example Payee", "method": "name inquiry"},
				)
			self.assertEqual(account.db_set.call_args.args[0]["aub_verified"], 1)

	def test_creates_draft_payment_entry_and_submitted_order(self):
		frappe.set_user("Administrator")
		company = frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": "_Test Payout Books " + self.suffix,
				"abbr": "B" + self.suffix,
				"country": "India",
				"default_currency": "INR",
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Banking Company Settings",
				"company": company.name,
				"enabled": "Yes",
				"validate_cutoff": "No",
				"default_mode_of_transfer": "NEFT",
			}
		).insert()
		bank_group = frappe.db.get_value(
			"Account", {"company": company.name, "account_type": "Bank", "is_group": 1}
		)
		bank_ledger = (
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": "Example Payout Bank",
					"company": company.name,
					"parent_account": bank_group,
					"account_type": "Bank",
					"account_currency": company.default_currency,
				}
			)
			.insert()
			.name
		)
		payable = frappe.db.get_value(
			"Account", {"company": company.name, "account_type": "Payable", "is_group": 0}
		)
		for name in ("Example Sending Bank", "Example Receiving Bank"):
			if not frappe.db.exists("Bank", name):
				frappe.get_doc({"doctype": "Bank", "bank_name": name}).insert()
		group = frappe.get_doc(
			{
				"doctype": "Supplier Group",
				"supplier_group_name": "_Test Payout Group " + self.suffix,
				"parent_supplier_group": "All Supplier Groups",
			}
		).insert()
		supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": "_Test Payout Supplier " + self.suffix,
				"supplier_group": group.name,
				"supplier_type": "Company",
				"default_currency": "INR",
			}
		).insert()
		banks = []
		for own in (True, False):
			bank = frappe.get_doc(
				{
					"doctype": "Bank Account",
					"name": "_Test Account " + str(own) + self.suffix,
					"account_name": "Example Account",
					"bank": "Example Sending Bank" if own else "Example Receiving Bank",
					"company": company.name,
					"account": bank_ledger if own else None,
					"is_company_account": int(own),
					"party_type": None if own else "Supplier",
					"party": None if own else supplier.name,
					"currency": "INR",
					"bank_account_no": "123456" if own else "654321",
					"branch_code": "ABCD0123456",
					"disabled": 0,
				}
			)
			bank.workflow_state = "Approved"
			bank.db_insert()
			banks.append(bank.name)
		if not frappe.db.exists("Mode of Transfer", "NEFT"):
			frappe.get_doc(
				{
					"doctype": "Mode of Transfer",
					"mode": "NEFT",
					"minimum_limit": 0,
					"maximum_limit": 999999,
					"priority": 0,
				}
			).insert()
		frappe.db.set_value(
			"Mode of Transfer",
			"NEFT",
			{"minimum_limit": 0, "maximum_limit": 999999, "disabled": 0, "priority": -1},
		)
		with (
			patch("requests.get", side_effect=AssertionError("Unexpected HTTP")),
			patch("requests.post", side_effect=AssertionError("Unexpected HTTP")),
			patch("aubanking.payouts.payment_order.require_role"),
			patch("aubanking.payouts.creation.require_role"),
		):
			name = api.create_payment_order(
				company.name,
				banks[0],
				[
					{
						"party_type": "Supplier",
						"party": supplier.name,
						"amount": 100,
						"party_bank_account": banks[1],
						"account": payable,
					},
				],
				"Vendor",
			)
		order = frappe.get_doc("Payment Order", name)
		self.assertEqual(order.docstatus, 1)
		self.assertEqual(order.summary[0].bank_account, banks[1])
		self.assertEqual(order.summary[0].amount, 100)
		self.assertEqual(order.summary[0].mode_of_transfer, "NEFT")
		with patch(
			"aubanking.payouts.creation.get_party_summary",
			return_value=[
				{
					"bank_account": banks[1],
					"party_type": "Supplier",
					"party": supplier.name,
					"amount": 200000,
					"mode_of_transfer": "RTGS",
				}
			],
		):
			explicit_name = api.create_payment_order(
				company.name,
				banks[0],
				[
					{
						"party_type": "Supplier",
						"party": supplier.name,
						"amount": 200000,
						"party_bank_account": banks[1],
						"account": payable,
					}
				],
				"Vendor",
			)
		self.assertEqual(frappe.get_doc("Payment Order", explicit_name).summary[0].mode_of_transfer, "RTGS")
		with patch(
			"aubanking.payouts.creation.get_party_summary",
			return_value=[
				{
					"bank_account": banks[1],
					"party_type": "Supplier",
					"party": supplier.name,
					"amount": 100,
					"mode_of_transfer": None,
				}
			],
		):
			defaulted_name = api.create_payment_order(
				company.name,
				banks[0],
				[
					{
						"party_type": "Supplier",
						"party": supplier.name,
						"amount": 100,
						"party_bank_account": banks[1],
						"account": payable,
					}
				],
				"Vendor",
			)
		self.assertEqual(frappe.get_doc("Payment Order", defaulted_name).summary[0].mode_of_transfer, "NEFT")
		entry = frappe.get_doc("Payment Entry", order.references[0].payment_entry)
		self.assertEqual(entry.docstatus, 0)
		self.assertEqual(entry.party_bank_account, banks[1])
		self.assertEqual(order.aub_created_by_maker, "Administrator")
		journal = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Bank Entry",
				"company": company.name,
				"posting_date": frappe.utils.today(),
				"cheque_no": "Test bank entry",
				"cheque_date": frappe.utils.today(),
				"accounts": [
					{
						"account": payable,
						"party_type": "Supplier",
						"party": supplier.name,
						"bank_account": banks[1],
						"debit_in_account_currency": 50,
					},
					{"account": bank_ledger, "credit_in_account_currency": 50},
				],
			}
		).insert()
		journal.submit()
		with patch("aubanking.payouts.creation.require_role"):
			mapped = frappe.get_doc("Payment Order", api.create_payment_order_from_bank_entry(journal.name))
		self.assertEqual(mapped.docstatus, 0)
		self.assertEqual(mapped.aub_source_name, journal.name)
		self.assertEqual(mapped.summary[0].amount, 50)

	def test_company_user_permission_blocks_other_company(self):
		frappe.set_user("Administrator")
		other = frappe.get_doc(
			{
				"doctype": "Company",
				"name": "_Test Other " + self.suffix,
				"company_name": "_Test Other " + self.suffix,
				"abbr": "O" + self.suffix,
				"country": "India",
				"default_currency": "INR",
			}
		)
		other.db_insert()
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": self.checker,
				"allow": "Company",
				"for_value": other.name,
				"apply_to_all_doctypes": 1,
			}
		).insert()
		frappe.set_user(self.checker)
		with patch(f"{UPSTREAM}.request.post") as post:
			with self.assertRaises(frappe.PermissionError):
				api.release_payout(self.order.name, transfer_mode="Single")
			post.assert_not_called()
