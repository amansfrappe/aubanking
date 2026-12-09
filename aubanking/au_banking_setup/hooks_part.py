HOOKS = {
	"required_apps": ["erpnext", "india_banking", "india_banking_connector"],
	"before_install": ["aubanking.au_banking_setup.install.setup_roles"],
	"after_install": ["aubanking.au_banking_setup.install.setup"],
	"after_migrate": ["aubanking.au_banking_setup.install.setup"],
	"aufrappe_settings_doctypes": {"Banking Company Settings": "Banking Settings"},
}
