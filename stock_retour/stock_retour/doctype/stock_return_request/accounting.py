from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt

from .customer_service import REQUEST_DOCTYPE, get_locked_request
from .warehouse import AWAITING_CREDIT, get_receipts, save_stage


ACCOUNTING_ROLE = "Stock Retour Comptabilité"
CLOSED = "Clôturé"


def get_pending_request(name):
    if (
        frappe.session.user != "Administrator"
        and ACCOUNTING_ROLE not in frappe.get_roles()
    ):
        frappe.throw(
            _("Cette action est réservée à la comptabilité StockRetour."),
            frappe.PermissionError,
        )

    request, _delivery = get_locked_request(name)
    if request.status != AWAITING_CREDIT:
        frappe.throw(_("Le dossier doit être en attente d’avoir."))

    get_receipts(request)
    return request


def validate_credit_note(request, credit_note_name):
    credit = frappe.get_doc("Sales Invoice", credit_note_name, for_update=True)
    credit.check_permission("read")

    if credit.docstatus != 1 or not cint(credit.is_return):
        frappe.throw(_("Sélectionne un avoir ERPNext validé."))

    if (
        credit.return_against != request.original_sales_invoice
        or credit.company != request.company
        or credit.customer != request.customer
    ):
        frappe.throw(_("Cet avoir ne correspond pas à la facture d’origine du dossier."))

    if cint(credit.update_stock):
        frappe.throw(_("L’avoir doit avoir la case Update Stock décochée."))

    original = frappe.get_doc("Sales Invoice", request.original_sales_invoice)
    original.check_permission("read")
    if original.docstatus != 1 or cint(original.is_return):
        frappe.throw(_("La facture d’origine doit être une facture de vente validée."))

    expected = {
        row.delivery_note_item: cint(row.received_qty)
        for row in request.items
        if cint(row.received_qty) > 0
    }
    if not expected:
        frappe.throw(_("Le dossier ne contient aucune quantité réceptionnée."))

    original_lines = {row.name: row for row in original.items}
    credited = defaultdict(float)

    for row in credit.items:
        source = original_lines.get(row.sales_invoice_item)
        if (
            not source
            or source.delivery_note != request.delivery_note
            or source.dn_detail not in expected
            or row.item_code != source.item_code
            or row.stock_uom != source.stock_uom
        ):
            frappe.throw(
                _("Ligne {0} : l’avoir contient une ligne étrangère à ce retour.")
                .format(row.idx)
            )

        quantity = flt(row.stock_qty)
        if quantity >= 0:
            frappe.throw(_("Ligne {0} : la quantité créditée doit être négative.").format(row.idx))

        credited[source.dn_detail] += -quantity

    if dict(credited) != expected:
        frappe.throw(
            _("Les quantités de l’avoir doivent correspondre aux quantités reçues, ligne par ligne.")
        )

    # Lecture verrouillante pour voir un rattachement effectué par
    # une autre requête pendant l’attente du verrou sur l’avoir.
    existing = frappe.db.get_value(
        REQUEST_DOCTYPE,
        {"credit_note": credit.name, "name": ["!=", request.name]},
        "name",
        for_update=True,
    )
    if existing:
        frappe.throw(_("Cet avoir est déjà rattaché à un autre dossier StockRetour."))

    return credit


@frappe.whitelist(methods=["POST"])
def attach_credit_note(name, credit_note):
    request = get_pending_request(name)

    if request.credit_note and request.credit_note != credit_note:
        frappe.throw(_("Un autre avoir est déjà rattaché à ce dossier."))

    credit = validate_credit_note(request, credit_note)
    request.credit_note = credit.name
    save_stage(request, AWAITING_CREDIT)

    return {"credit_note": credit.name}


@frappe.whitelist(methods=["POST"])
def detach_credit_note(name, reason):
    request = get_pending_request(name)
    reason = reason.strip() if isinstance(reason, str) else ""
    if not reason:
        frappe.throw(_("Saisis le motif du détachement."))
    if not request.credit_note:
        frappe.throw(_("Aucun avoir n’est rattaché à ce dossier."))

    credit = frappe.get_doc("Sales Invoice", request.credit_note, for_update=True)
    credit.check_permission("read")
    request.credit_note = None
    save_stage(request, AWAITING_CREDIT)
    request.add_comment("Comment", _("Avoir {0} détaché. Motif : {1}").format(
        frappe.utils.escape_html(credit.name), frappe.utils.escape_html(reason)
    ))


@frappe.whitelist(methods=["POST"])
def close_return(name):
    request = get_pending_request(name)

    if not request.credit_note:
        frappe.throw(_("Rattache un avoir validé avant de clôturer le dossier."))

    validate_credit_note(request, request.credit_note)
    save_stage(request, CLOSED)

    return {"status": request.status, "credit_note": request.credit_note}