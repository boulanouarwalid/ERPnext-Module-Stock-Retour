import frappe


ROLES = (
    "Stock Retour Service Client",
    "Stock Retour Magasin",
    "Stock Retour Comptabilité",
)


def ensure_roles():
    for name in ROLES:
        if not frappe.db.exists("Role", name):
            frappe.get_doc({"doctype": "Role", "role_name": name}).insert(
                ignore_permissions=True, ignore_if_duplicate=True
            )
