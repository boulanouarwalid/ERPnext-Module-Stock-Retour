from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt


LINKED_FIELDS = {
    "Delivery Note": ("delivery_note", "return_delivery_note"),
    "Stock Entry": ("stock_transfer",),
    "Sales Invoice": ("original_sales_invoice", "credit_note"),
}
INACTIVE_STATES = ("Brouillon", "Refusé", "Annulé")


def prevent_linked_cancellation(doc, method=None):
    if doc.doctype == "Delivery Note" and frappe.db.get_value(
        "Stock Return Receipt", {"delivery_note": doc.name}, "name", for_update=True
    ):
        blocked_cancellation()

    for field in LINKED_FIELDS[doc.doctype]:
        filters = {field: doc.name}
        if field in ("delivery_note", "original_sales_invoice"):
            filters["status"] = ["not in", INACTIVE_STATES]

        if frappe.db.get_value("Stock Return Request", filters, "name", for_update=True):
            blocked_cancellation()


def blocked_cancellation():
    frappe.throw(
        _("Annulation impossible : ce document est lié à un retour StockRetour actif ou clôturé.")
    )


def guard_standard_delivery_return(doc, method=None):
    if not doc.is_return or not doc.return_against or doc.flags.stock_retour_receipt:
        return

    # Même verrou que StockRetour avant de lire les réservations actives.
    source = frappe.get_doc("Delivery Note", doc.return_against, for_update=True)
    if frappe.db.get_value(
        "Stock Return Request",
        {"delivery_note": doc.return_against, "status": "Autorisé"},
        "name",
        for_update=True,
    ):
        frappe.throw(
            _("Un dossier StockRetour réserve cette livraison. Réceptionne le retour depuis ce dossier.")
        )

    available_by_item = defaultdict(float)
    available_by_line = {}
    for row in source.items:
        remaining = flt(row.stock_qty) - abs(flt(row.returned_qty))
        available_by_item[row.item_code] += remaining
        available_by_line[row.name] = remaining

    for row in doc.items:
        quantity = abs(flt(row.stock_qty))
        available_by_item[row.item_code] -= quantity
        if row.dn_detail:
            available_by_line[row.dn_detail] = available_by_line.get(row.dn_detail, 0) - quantity
        if available_by_item[row.item_code] < -0.000001 or (
            row.dn_detail and available_by_line[row.dn_detail] < -0.000001
        ):
            frappe.throw(_("Le solde retournable a changé. Actualise le bon de retour."))


def guard_stock_credit_note(doc, method=None):
    if not (doc.is_return and doc.update_stock):
        return

    linked_delivery = any(row.delivery_note for row in doc.items)
    if doc.return_against and not linked_delivery:
        linked_delivery = frappe.db.exists(
            "Sales Invoice Item",
            {"parent": doc.return_against, "delivery_note": ["is", "set"]},
        )

    if linked_delivery:
        frappe.throw(
            _("Pour une vente issue d’une livraison, utilise un bon de retour et décoche Update Stock sur l’avoir.")
        )
