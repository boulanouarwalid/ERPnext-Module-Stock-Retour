import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate, nowtime
from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_return

from .customer_service import AUTHORIZED, get_locked_request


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

        if source.uom != source.stock_uom or flt(source.conversion_factor) != 1:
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
    return_note.submit()
    return return_note


@frappe.whitelist(methods=["POST"])
def receive_in_quarantine(name, quantities):
    check_warehouse_role()
    request, delivery = get_locked_request(name)

    # Un nouvel appel après succès renvoie le bon déjà validé.
    if request.return_delivery_note:
        return_note = frappe.get_doc("Delivery Note", request.return_delivery_note)
        return_note.check_permission("read")
        if return_note.docstatus != 1:
            frappe.throw(_("Le bon de retour lié doit être validé."))
        return {"return_delivery_note": return_note.name}

    if request.status != AUTHORIZED:
        frappe.throw(_("Seul un dossier autorisé peut être réceptionné."))

    received = parse_quantities(request, quantities)
    if not any(received.values()):
        frappe.throw(_("Réceptionne au moins une unité."))

    for row in request.items:
        if received[row.name] > cint(row.approved_qty):
            frappe.throw(
                _("Ligne {0} : la quantité reçue dépasse la quantité autorisée.")
                .format(row.idx)
            )

    settings = get_warehouse_settings(request.company)
    return_note = make_quarantine_return(
        delivery, request, received, settings.quarantine_warehouse
    )

    for row in request.items:
        row.received_qty = received[row.name]

    request.return_delivery_note = return_note.name
    save_stage(request, RECEIVED)
    return {"return_delivery_note": return_note.name}


@frappe.whitelist(methods=["POST"])
def validate_inspection(name, quantities):
    check_warehouse_role()
    request, _delivery = get_locked_request(name)

    if request.status != RECEIVED or not request.return_delivery_note:
        frappe.throw(_("Le dossier doit être réceptionné et en attente de contrôle."))

    if request.stock_transfer:
        frappe.throw(_("Ce dossier possède déjà un transfert."))

    return_note = frappe.get_doc(
        "Delivery Note", request.return_delivery_note, for_update=True
    )
    return_note.check_permission("read")
    if (
        return_note.docstatus != 1
        or not return_note.is_return
        or return_note.return_against != request.delivery_note
    ):
        frappe.throw(_("Le bon de retour lié doit être un retour validé de cette livraison."))

    # Utilise l’entrepôt où les articles ont réellement été réceptionnés,
    # même si le paramètre de quarantaine a changé depuis.
    source_warehouses = {row.warehouse for row in return_note.items}
    if len(source_warehouses) != 1 or not all(source_warehouses):
        frappe.throw(_("Le bon de retour doit avoir un seul entrepôt de réception."))

    quarantine = source_warehouses.pop()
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

    save_stage(request, AWAITING_CREDIT)
    return {"stock_transfer": request.stock_transfer or None}