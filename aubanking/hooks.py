from aubanking.hooks_loader import collect as _collect

app_name = "aubanking"
app_title = "Banking"
app_publisher = "Aman Upadhayay"
app_description = "Bank API integrations for ERPNext (ICICI statement sync)"
app_email = "amanupadhayay2906@gmail.com"
app_license = "mit"

required_apps = ["frappe", "erpnext", "india_banking", "india_banking_connector"]

globals().update(_collect())
