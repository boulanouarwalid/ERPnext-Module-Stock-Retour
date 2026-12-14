import re

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate, nowtime, now_datetime
from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_return

from .customer_service import AUTHORIZED, get_locked_request, uses_stock_uom


WAREHOUSE_ROLE = "Stock Retour Magasin"
RECEIVED = "Réceptionné"
AWAITING_CREDIT = "En attente d’avoir"


def check_warehouse_role():
    if frappe.session.user == "Administrator":
        return

    if WAREHOUSE_ROLE not in frappe.get_roles():
        frappe.throw(
            _("Cette action est réservée au magasin StockRetour."),
            frappe.PermissionError,
        )


def get_warehouse_settings(company):
    settings = frappe.get_single("Stock Return Settings")

    if settings.company != company:
        frappe.throw(_("Configure StockRetour pour la société de ce dossier."))

    names = (settings.quarantine_warehouse, settings.sellable_warehouse)
    if not all(names) or names[0] == names[1]:
        frappe.throw(_("Configure deux entrepôts distincts dans Stock Return Settings."))

    for name in names:
        warehouse = frappe.get_doc("Warehouse", name)
        if warehouse.company != company or warehouse.is_group or warehouse.disabled:
            frappe.throw(
                _("L’entrepôt {0} doit être actif et rattaché à la société du dossier.")
                .format(name)
            )

    return settings


def parse_quantities(request, quantities):
    values = frappe.parse_json(quantities)
    expected_rows = {row.name for row in request.items}

    if not isinstance(values, dict) or set(values) != expected_rows:
        frappe.throw(_("Les lignes ont changé. Recharge le dossier et réessaie."))

    result = {}
    for row in request.items:
        value = values[row.name]
        if (
            type(value) not in (int, float)
            or not 0 <= value <= row.delivered_qty
            or int(value) != value
        ):
            frappe.throw(_("Ligne {0} : saisis une quantité entière valide.").format(row.idx))

        result[row.name] = int(value)

    return result


def save_stage(request, status):
    # Même convention que customer_service.py pour une action validée côté serveur.
    request.flags.stock_return_workflow = True
    request.status = status
    request.save()


def make_quarantine_return(delivery, request, quantities, warehouse):
    original_rows = {row.name: row for row in delivery.items}
    selected = {
        row.delivery_note_item: quantities[row.name]
        for row in request.items
        if quantities[row.name] > 0
    }

    for source_name, quantity in selected.items():
        source = original_rows.get(source_name)
        if not source:
            frappe.throw(_("Une ligne du dossier ne correspond plus à la livraison."))

        if not uses_stock_uom(source):
            frappe.throw(
                _("L’article {0} doit avoir été livré dans son unité de stock.")
                .format(source.item_code)
            )

        available = flt(source.stock_qty) - abs(flt(source.returned_qty))
        if quantity > available:
            frappe.throw(
                _("Il ne reste que {0} unité(s) retournable(s) pour {1}.")
                .format(max(0, available), source.item_code)
            )

    return_note = make_sales_return(delivery.name)
    return_note.set_warehouse = warehouse
    return_note.posting_date = nowdate()
    return_note.posting_time = nowtime()
    return_note.set_posting_time = 1

    mapped = {}
    for row in return_note.items:
        if row.dn_detail in selected:
            if row.dn_detail in mapped:
                frappe.throw(_("ERPNext a généré deux lignes pour le même article livré."))
            mapped[row.dn_detail] = row

    if set(mapped) != set(selected):
        frappe.throw(_("ERPNext n’a pas généré toutes les lignes attendues du retour."))

    return_note.set("items", [
        row for row in return_note.items if row.dn_detail in selected
    ])

    for index, row in enumerate(return_note.items, start=1):
        quantity = selected[row.dn_detail]
        row.idx = index
        row.qty = -quantity
        row.stock_qty = -quantity
        row.warehouse = warehouse

    return_note.insert()
    return_note.flags.stock_retour_receipt = True
    return_note.submit()
    return return_note


def get_case_quarantine(request, settings):
    if request.quarantine_location:
        return request.quarantine_location

    template = frappe.get_doc("Warehouse", settings.quarantine_warehouse)
    # Un entrepôt dédié, voisin de la quarantaine configurée.
    warehouse = frappe.get_doc({
        "doctype": "Warehouse",
        "warehouse_name": f"Quarantaine {request.name}",
        "company": request.company,
        "parent_warehouse": template.parent_warehouse,
        "is_group": 0,
    })
    # Le magasin a le droit de réceptionner. Cette création est limitée
    # à un entrepôt dérivé du dossier et des paramètres administrateur.
    warehouse.insert(ignore_permissions=True)
    request.quarantine_location = warehouse.name
    return warehouse.name


def get_receipts(request):
    names = [row.delivery_note for row in request.receipts]
    if request.return_delivery_note and request.return_delivery_note not in names:
        names.append(request.return_delivery_note)
    if not names:
        frappe.throw(_("Le dossier ne possède pas de bon de retour."))

    receipts = []
    for name in names:
        receipt = frappe.get_doc("Delivery Note", name)
        receipt.check_permission("read")
        if (
            receipt.docstatus != 1
            or not receipt.is_return
            or receipt.return_against != request.delivery_note
        ):
            frappe.throw(_("Chaque bon lié doit être un retour validé de cette livraison."))
        receipts.append(receipt)
    return receipts


@frappe.whitelist(methods=["POST"])
def receive_in_quarantine(name, quantities, operation_id):
    check_warehouse_role()
    if not isinstance(operation_id, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", operation_id):
        frappe.throw(_("Identifiant de réception invalide."))

    request, delivery = get_locked_request(name)
    for row in request.receipts:
        if row.operation_id == operation_id:
            frappe.get_doc("Delivery Note", row.delivery_note).check_permission("read")
            return {"return_delivery_note": row.delivery_note}

    if request.status != AUTHORIZED:
        frappe.throw(_("La réception de ce dossier est terminée ou le retour n’est pas autorisé."))

    received = parse_quantities(request, quantities)
    if not any(received.values()):
        frappe.throw(_("Réceptionne au moins une unité."))

    for row in request.items:
        if received[row.name] + cint(row.received_qty) > cint(row.approved_qty):
            frappe.throw(
                _("Ligne {0} : le cumul reçu dépasse la quantité autorisée.").format(row.idx)
            )

    settings = get_warehouse_settings(request.company)
    quarantine = get_case_quarantine(request, settings)
    return_note = make_quarantine_return(delivery, request, received, quarantine)

    for row in request.items:
        row.received_qty = cint(row.received_qty) + received[row.name]

    request.append("receipts", {"delivery_note": return_note.name, "operation_id": operation_id})
    request.return_delivery_note = return_note.name
    complete = all(row.received_qty == row.approved_qty for row in request.items)
    save_stage(request, RECEIVED if complete else AUTHORIZED)
    return {"return_delivery_note": return_note.name}


@frappe.whitelist(methods=["POST"])
def finish_receiving(name):
    check_warehouse_role()
    request, _delivery = get_locked_request(name)
    if request.status != AUTHORIZED:
        frappe.throw(_("Le dossier doit être autorisé et sa réception encore ouverte."))
    get_receipts(request)
    save_stage(request, RECEIVED)


@frappe.whitelist(methods=["POST"])
def validate_inspection(name, quantities):
    check_warehouse_role()
    request, _delivery = get_locked_request(name)

    if request.status != RECEIVED or not request.return_delivery_note:
        frappe.throw(_("Le dossier doit être réceptionné et en attente de contrôle."))

    if request.stock_transfer:
        frappe.throw(_("Ce dossier possède déjà un transfert."))

    receipts = get_receipts(request)
    warehouses = {row.warehouse for receipt in receipts for row in receipt.items}
    if len(warehouses) != 1 or not all(warehouses):
        frappe.throw(_("Toutes les réceptions doivent utiliser la même quarantaine."))
    quarantine = warehouses.pop()
    if request.quarantine_location and request.quarantine_location != quarantine:
        frappe.throw(_("La quarantaine des bons ne correspond pas à celle du dossier."))
    settings = get_warehouse_settings(request.company)
    if quarantine == settings.sellable_warehouse:
        frappe.throw(_("L’entrepôt vendable doit être distinct de celui de réception."))

    resellable = parse_quantities(request, quantities)
    transfer_items = []

    for row in request.items:
        quantity = resellable[row.name]
        if quantity > cint(row.received_qty):
            frappe.throw(
                _("Ligne {0} : la quantité revendable dépasse la quantité reçue.")
                .format(row.idx)
            )

        row.resellable_qty = quantity
        row.quarantine_qty = cint(row.received_qty) - quantity

        if quantity:
            transfer_items.append({
                "item_code": row.item_code,
                "qty": quantity,
                "uom": row.uom,
                "stock_uom": row.uom,
                "conversion_factor": 1,
                "s_warehouse": quarantine,
                "t_warehouse": settings.sellable_warehouse,
            })

    if transfer_items:
        transfer = frappe.new_doc("Stock Entry")
        transfer.company = request.company
        transfer.stock_entry_type = "Material Transfer"
        transfer.purpose = "Material Transfer"
        transfer.set("items", transfer_items)
        transfer.insert()
        transfer.submit()
        request.stock_transfer = transfer.name

    request.awaiting_credit_since = now_datetime()
    save_stage(request, AWAITING_CREDIT)
    return {"stock_transfer": request.stock_transfer or None}