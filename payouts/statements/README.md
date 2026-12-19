# Bank Statements

Statement retrieval remains owned by the banking dependencies; no duplicate poller
is installed. On Bank Transaction creation for an enabled India Company, exact
UTR matching looks for one submitted Payment Order row for the same Company and
bank account. Its submitted outgoing Payment Entry is linked using ERPNext's
allocation API. Existing allocations, unmatched records, deposits and ambiguous
matches are left alone; ambiguity creates an Error Log for manual reconciliation.

The same line is then matched to one payout row. A withdrawal settles a
Processed row and reconciles its Payment Entry, or records a Failed or Rejected
row without changing the voucher. A later credit of that reference reverses a
settled row the same way a failed payout does: the Payment Entry is cancelled
through its cancel API, the row becomes Failed, and the registered producer is
notified once. A replay of that credit does nothing again. The match uses the
statement Company and bank account only.

After that, `aubanking_bank_transaction_created(doc)` notifies optional
consumers such as feeflow. Consumers register dotted functions in hooks; no
optional app is imported. The callback also receives unmatched deposits so a
consumer can match its own settlement receipt. Tests never call a bank.
