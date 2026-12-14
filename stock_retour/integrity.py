import frappe
from frappe import _


LINKED_FIELDS = {
    "Delivery Note": ("delivery_note", "return_delivery_note"),
    "Stock Entry": ("stock_transfer",),
    "Sales Invoice": ("original_sales_invoice", "credit_note"),
}
INACTIVE_STATES = ("Brouillon", "Refusé", "Annulé")


def prevent_linked_cancellation(doc, method=None):
    for field in LINKED_FIELDS[doc.doctype]:
        filters = {field: doc.name}
        if field in ("delivery_note", "original_sales_invoice"):
            filters["status"] = ["not in", INACTIVE_STATES]

        if frappe.db.get_value("Stock Return Request", filters, "name", for_update=True):
            frappe.throw(
                _("Annulation impossible : ce document est lié à un retour StockRetour actif ou clôturé.")
            )
