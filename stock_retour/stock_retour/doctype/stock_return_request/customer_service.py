
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt


REQUEST_DOCTYPE = "Stock Return Request"
SERVICE_ROLE = "Stock Retour Service Client"

DRAFT = "Brouillon"
AUTHORIZED = "Autorisé"
REFUSED = "Refusé"
CANCELLED = "Annulé"


def check_service_role():
    if frappe.session.user == "Administrator":
        return

    if SERVICE_ROLE not in frappe.get_roles():
        frappe.throw(
            _("Cette action est réservée au service client StockRetour."),
            frappe.PermissionError,
        )


def get_delivery(name, *, for_update=False):
    delivery = frappe.get_doc("Delivery Note", name, for_update=for_update)
    delivery.check_permission("read")

    if delivery.docstatus != 1 or cint(delivery.is_return):
        frappe.throw(_("Sélectionne un bon de livraison d’origine validé."))

    return delivery


def uses_stock_uom(row):
    return bool(row.stock_uom and row.uom == row.stock_uom and flt(row.conversion_factor) == 1)


def supported_lines(delivery):
    lines = {}

    for row in delivery.items:
        item = frappe.get_cached_doc("Item", row.item_code)
        quantity = flt(row.stock_qty)

        if (
            not item.is_stock_item
            or item.has_serial_no
            or item.has_batch_no
            or not uses_stock_uom(row)
            or quantity <= 0
            or not quantity.is_integer()
        ):
            continue

        lines[row.name] = row

    return lines


@frappe.whitelist(methods=["POST"])
def load_delivery(delivery_note):
    check_service_role()
    delivery = get_delivery(delivery_note)
    lines = supported_lines(delivery)

    if not lines:
        frappe.throw(
            _("Aucune ligne compatible : utilise un article stocké, non suivi par lot ou série, livré en quantité entière dans son unité de stock.")
        )

    return {
        "company": delivery.company,
        "customer": delivery.customer,
        "items": [
            {
                "delivery_note_item": row.name,
                "item_code": row.item_code,
                "uom": row.stock_uom,
                "delivered_qty": cint(row.stock_qty),
                "requested_qty": 0,
            }
            for row in lines.values()
        ],
    }


def validate_draft(request, delivery):
    request.company = delivery.company
    request.customer = delivery.customer
    lines = supported_lines(delivery)
    selected = set()

    if not request.items:
        frappe.throw(_("Charge au moins une ligne de livraison."))

    for row in request.items:
        source = lines.get(row.delivery_note_item)
        if not source or source.name in selected:
            frappe.throw(
                _("Ligne {0} : référence absente, incompatible ou dupliquée.")
                .format(row.idx)
            )

        selected.add(source.name)
        quantity = flt(row.requested_qty)

        if not quantity.is_integer() or not 1 <= quantity <= flt(source.stock_qty):
            frappe.throw(
                _("Ligne {0} : saisis une quantité entière entre 1 et {1}.")
                .format(row.idx, cint(source.stock_qty))
            )

        # Les valeurs de référence viennent du bon de livraison.
        row.item_code = source.item_code
        row.uom = source.stock_uom
        row.delivered_qty = cint(source.stock_qty)

    invoice = frappe.get_doc("Sales Invoice", request.original_sales_invoice)
    invoice.check_permission("read")

    if (
        invoice.docstatus != 1
        or cint(invoice.is_return)
        or invoice.company != delivery.company
        or invoice.customer != delivery.customer
    ):
        frappe.throw(
            _("Choisis une facture de vente validée pour ce client et cette société.")
        )

    invoiced = defaultdict(float)
    for row in invoice.items:
        source = lines.get(row.dn_detail)
        if (
            source
            and row.delivery_note == delivery.name
            and row.item_code == source.item_code
        ):
            invoiced[source.name] += flt(row.stock_qty)

    for row in request.items:
        if invoiced[row.delivery_note_item] < row.delivered_qty:
            frappe.throw(
                _("Ligne {0} : la facture choisie doit couvrir toute cette ligne de livraison.")
                .format(row.idx)
            )


def get_locked_request(name):
    # Verrouille d’abord la livraison, puis le dossier.
    delivery_name = frappe.db.get_value(REQUEST_DOCTYPE, name, "delivery_note")
    if not delivery_name:
        frappe.throw(_("Ce dossier n’a pas de bon de livraison."))

    delivery = get_delivery(delivery_name, for_update=True)
    request = frappe.get_doc(REQUEST_DOCTYPE, name, for_update=True)
    request.check_permission("write")

    if request.delivery_note != delivery.name:
        frappe.throw(_("Le dossier a changé. Recharge le formulaire puis réessaie."))

    return request, delivery


def check_available_quantities(request, delivery):
    # Lecture verrouillante pour voir les réservations validées par une
    # autre requête pendant que celle-ci attendait le verrou de la livraison.
    reservations = frappe.db.sql(
        """
        SELECT line.delivery_note_item, line.approved_qty
          FROM `tabStock Return Request` AS request
          JOIN `tabStock Return Request Item` AS line
            ON line.parent = request.name
           AND line.parenttype = 'Stock Return Request'
           AND line.parentfield = 'items'
         WHERE request.delivery_note = %(delivery)s
           AND request.status = %(status)s
           AND request.name != %(current_request)s
           AND IFNULL(request.return_delivery_note, '') = ''
         FOR UPDATE
        """,
        {
            "delivery": delivery.name,
            "status": AUTHORIZED,
            "current_request": request.name,
        },
        as_dict=True,
    )

    reserved = defaultdict(float)
    for line in reservations:
        reserved[line.delivery_note_item] += flt(line.approved_qty)

    delivered = {row.name: row for row in delivery.items}
    for row in request.items:
        source = delivered[row.delivery_note_item]
        available = max(
            0,
            flt(source.stock_qty)
            - abs(flt(source.returned_qty))
            - reserved[source.name],
        )

        if flt(row.requested_qty) > available:
            frappe.throw(
                _("Ligne {0} ({1}) : {2} demandée(s), {3} disponible(s).")
                .format(row.idx, row.item_code, row.requested_qty, available)
            )


@frappe.whitelist(methods=["POST"])
def decide(name, action, reason=None):
    check_service_role()
    transitions = {
        "authorize": (DRAFT, AUTHORIZED),
        "refuse": (DRAFT, REFUSED),
        "cancel": (AUTHORIZED, CANCELLED),
    }

    if action not in transitions:
        frappe.throw(_("Action de retour inconnue."))

    request, delivery = get_locked_request(name)
    expected_status, next_status = transitions[action]

    if request.status != expected_status:
        frappe.throw(
            _("Cette action exige l’état {0}. État actuel : {1}.")
            .format(expected_status, request.status)
        )

    if request.return_delivery_note:
        frappe.throw(_("Ce dossier possède déjà une réception."))

    if action == "authorize":
        validate_draft(request, delivery)
        check_available_quantities(request, delivery)

        for row in request.items:
            row.approved_qty = row.requested_qty
    else:
        reason = (reason or "").strip()
        if not reason:
            frappe.throw(_("Saisis un motif."))
        request.decision_reason = reason

    request.flags.stock_return_workflow = True
    request.status = next_status
    request.save()

    return {"status": request.status}