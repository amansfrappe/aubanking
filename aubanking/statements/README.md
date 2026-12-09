# Bank Statements

Statement retrieval remains owned by the banking dependencies; no duplicate poller
is installed. On Bank Transaction creation for an enabled India Company, exact
UTR matching looks for one submitted Payment Order row for the same Company and
bank account. Its submitted outgoing Payment Entry is linked using ERPNext's
allocation API. Existing allocations, unmatched records, deposits and ambiguous
matches are left alone; ambiguity creates an Error Log for manual reconciliation.

After matching, `aubanking_bank_transaction_created(doc)` notifies optional
consumers such as aufees. Consumers register dotted functions in hooks; no
optional app is imported. The callback also receives unmatched deposits so it
can handle fee settlements. Tests register fake hooks and never call a bank.
