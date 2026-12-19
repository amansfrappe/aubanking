HOOKS = {
	"before_install": ["payouts.banking_setup.install.setup_roles"],
	"after_install": ["payouts.banking_setup.install.setup"],
	"after_migrate": ["payouts.banking_setup.install.setup"],
	"aufrappe_settings_doctypes": {"Banking Company Settings": "Banking Settings"},
}
