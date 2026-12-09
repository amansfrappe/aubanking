from importlib import import_module

MODULES = ("au_banking_setup", "payouts", "connector_extensions", "statements", "pki")


def collect():
	hooks = {}
	for module in MODULES:
		for key, value in import_module(f"aubanking.{module}.hooks_part").HOOKS.items():
			if key in hooks:
				raise ValueError(f"hooks key {key} is defined by more than one module")
			hooks[key] = value
	return hooks
