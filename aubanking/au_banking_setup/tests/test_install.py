import frappe
from frappe.tests import IntegrationTestCase

from aubanking.au_banking_setup.install import ROLES, setup_roles


class TestInstall(IntegrationTestCase):
	def test_roles_are_unique_and_desk_enabled(self):
		setup_roles()
		setup_roles()
		for role in ROLES:
			self.assertEqual(frappe.db.count("Role", {"role_name": role}), 1)
			self.assertEqual(frappe.db.get_value("Role", role, "desk_access"), 1)
