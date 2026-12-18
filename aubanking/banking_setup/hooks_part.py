HOOKS = {
	"before_install": ["aubanking.banking_setup.install.setup_roles"],
	"after_install": ["aubanking.banking_setup.install.setup"],
	"after_migrate": ["aubanking.banking_setup.install.setup"],
	"aufrappe_settings_doctypes": {"Banking Company Settings": "Banking Settings"},
}
