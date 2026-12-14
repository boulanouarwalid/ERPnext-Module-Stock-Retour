import frappe
from frappe import _

from stock_retour.stock_retour.doctype.stock_return_request.accounting import (
    ACCOUNTING_ROLE,
)
from stock_retour.stock_retour.doctype.stock_return_request.warehouse import (
    AWAITING_CREDIT,
)


def execute(filters=None):
    if (
        frappe.session.user != "Administrator"
        and ACCOUNTING_ROLE not in frappe.get_roles()
    ):
        frappe.throw(_("Ce rapport est réservé à la comptabilité StockRetour."),
                     frappe.PermissionError)

    filters = frappe._dict(filters or {})
    criteria = {"status": AWAITING_CREDIT}

    if filters.get("customer"):
        criteria["customer"] = filters.customer
    if filters.get("company"):
        criteria["company"] = filters.company

    columns = [
        {
            "label": _("Dossier de retour"),
            "fieldname": "name",
            "fieldtype": "Link",
            "options": "Stock Return Request",
            "width": 180,
        },
        {
            "label": _("Client"),
            "fieldname": "customer",
            "fieldtype": "Link",
            "options": "Customer",
            "width": 180,
        },
        {
            "label": _("Société"),
            "fieldname": "company",
            "fieldtype": "Link",
            "options": "Company",
            "width": 150,
        },
        {
            "label": _("Facture d’origine"),
            "fieldname": "original_sales_invoice",
            "fieldtype": "Link",
            "options": "Sales Invoice",
            "width": 170,
        },
        {
            "label": _("Avoir"),
            "fieldname": "credit_note",
            "fieldtype": "Link",
            "options": "Sales Invoice",
            "width": 170,
        },
        {
            "label": _("En attente depuis"),
            "fieldname": "awaiting_credit_since",
            "fieldtype": "Datetime",
            "width": 175,
        },
        {
            "label": _("Action attendue"),
            "fieldname": "next_action",
            "fieldtype": "Data",
            "width": 180,
        },
    ]

    data = frappe.get_list(
        "Stock Return Request",
        filters=criteria,
        fields=["name", "customer", "company", "original_sales_invoice", "credit_note", "awaiting_credit_since"],
        order_by="creation asc, name asc",
        limit_page_length=0,
    )

    data.sort(key=lambda row: (row.awaiting_credit_since is None, row.awaiting_credit_since or row.name))
    for row in data:
        row["next_action"] = (
            _("Clôturer le dossier") if row.credit_note else _("Rattacher l’avoir")
        )

    return columns, data