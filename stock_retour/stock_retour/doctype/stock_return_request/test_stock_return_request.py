import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return
from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_invoice
from erpnext.stock.doctype.item.test_item import make_item

from ...report.stock_retour_dossiers_en_attente.stock_retour_dossiers_en_attente import execute

from .accounting import attach_credit_note, close_return
from .customer_service import decide, load_delivery, uses_stock_uom
from .warehouse import receive_in_quarantine, validate_inspection


class TestStockReturnRequest(FrappeTestCase):
    def test_complete_return_with_reservation_limit(self):
        company = frappe.get_doc("Company", frappe.db.get_value("Company", {}, "name"))
        warehouse = frappe.db.get_value(
            "Warehouse", {"company": company.name, "warehouse_name": "Stores", "is_group": 0, "disabled": 0}, "name"
        )
        quarantine = frappe.get_doc({
            "doctype": "Warehouse",
            "warehouse_name": f"StockRetour quarantine {frappe.generate_hash(length=6)}",
            "company": company.name,
        }).insert().name
        settings = frappe.get_single("Stock Return Settings")
        settings.update({
            "company": company.name,
            "quarantine_warehouse": quarantine,
            "sellable_warehouse": warehouse,
        })
        settings.save()

        item = make_item(properties={"is_stock_item": 1, "stock_uom": "Nos"})
        customer = frappe.get_doc({
            "doctype": "Customer",
            "customer_name": f"StockRetour customer {frappe.generate_hash(length=6)}",
            "customer_type": "Company",
            "customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}),
            "territory": frappe.db.get_value("Territory", {"is_group": 0}),
        }).insert()

        opening = frappe.get_doc({
            "doctype": "Stock Entry",
            "company": company.name,
            "stock_entry_type": "Material Receipt",
            "purpose": "Material Receipt",
            "items": [{
                "item_code": item.name, "qty": 20, "basic_rate": 100,
                "t_warehouse": warehouse,
            }],
        }).insert()
        opening.submit()

        delivery = frappe.get_doc({
            "doctype": "Delivery Note",
            "company": company.name,
            "customer": customer.name,
            "items": [{
                "item_code": item.name, "qty": 10, "rate": 150, "warehouse": warehouse,
            }],
        }).insert()
        delivery.submit()
        self.assertEqual(self.stock(item.name, warehouse), 10)

        invoice = make_sales_invoice(delivery.name)
        invoice.update_stock = 0
        invoice.insert()
        invoice.submit()

        request = self.create_request(delivery, invoice, 3)
        decide(request.name, "authorize")
        excess = self.create_request(delivery, invoice, 8)
        with self.assertRaisesRegex(frappe.ValidationError, "7.*disponible"):
            decide(excess.name, "authorize")
        self.assertEqual(excess.reload().status, "Brouillon")

        key = request.items[0].name
        receipt = receive_in_quarantine(request.name, {key: 3})
        self.assertEqual(receive_in_quarantine(request.name, {key: 3}), receipt)
        self.assertEqual(self.stock(item.name, quarantine), 3)

        transfer = validate_inspection(request.name, {key: 2})
        self.assertEqual(self.stock(item.name, warehouse), 12)
        self.assertEqual(self.stock(item.name, quarantine), 1)
        self.assertEqual(request.reload().status, "En attente d’avoir")
        self.assertEqual(request.items[0].quarantine_qty, 1)
        _, pending = execute({"customer": customer.name})
        self.assertEqual([row.name for row in pending], [request.name])

        with self.assertRaises(frappe.ValidationError):
            close_return(request.name)

        credit = make_sales_return(invoice.name)
        credit.update_stock = 0
        credit.items[0].qty = -3
        credit.insert()
        credit.submit()
        self.assertEqual(credit.base_net_total, -450)
        attach_credit_note(request.name, credit.name)
        self.assertEqual(close_return(request.name)["status"], "Clôturé")
        self.assertEqual(execute({"customer": customer.name})[1], [])
        self.assertEqual(self.stock(item.name, warehouse), 12)
        self.assertEqual(self.stock(item.name, quarantine), 1)
        self.assertFalse(frappe.db.exists("Stock Ledger Entry", {"voucher_no": credit.name}))

        for doctype, name in (
            ("Delivery Note", receipt["return_delivery_note"]),
            ("Stock Entry", transfer["stock_transfer"]),
            ("Sales Invoice", credit.name),
        ):
            with self.assertRaisesRegex(frappe.ValidationError, "Annulation impossible"):
                frappe.get_doc(doctype, name).cancel()

        movements = {
            delivery.name: {warehouse: -10},
            receipt["return_delivery_note"]: {quarantine: 3},
            transfer["stock_transfer"]: {quarantine: -2, warehouse: 2},
        }
        for voucher, expected in movements.items():
            ledger = frappe.get_all(
                "Stock Ledger Entry",
                filters={"voucher_no": voucher, "item_code": item.name, "is_cancelled": 0},
                fields=["warehouse", "actual_qty"],
                order_by="warehouse",
            )
            actual = {row.warehouse: row.actual_qty for row in ledger}
            self.assertEqual(actual, expected)
            print(f"StockRetour registre: {voucher}: {actual}")

        print(
            f"\nStockRetour recette: {delivery.name}, {invoice.name}, {request.name}, "
            f'{receipt["return_delivery_note"]}, {transfer["stock_transfer"]}, {credit.name}; '
            "stock vendable=12, quarantaine=1"
        )

    def test_only_stock_uom_is_supported(self):
        self.assertTrue(uses_stock_uom(frappe._dict(uom="Nos", stock_uom="Nos", conversion_factor=1)))
        self.assertFalse(uses_stock_uom(frappe._dict(uom="Box", stock_uom="Nos", conversion_factor=10)))
        self.assertFalse(uses_stock_uom(frappe._dict(uom="Box", stock_uom="Nos", conversion_factor=1)))

    def test_roles_and_permissions_are_installed(self):
        expected = {
            "Stock Retour Service Client": (1, 1, 1, 0),
            "Stock Retour Magasin": (1, 0, 1, 0),
            "Stock Retour Comptabilité": (1, 0, 1, 1),
        }
        for role in expected:
            self.assertTrue(frappe.db.exists("Role", role))
        permissions = {
            row.role: (row.read, row.create, row.write, row.report)
            for row in frappe.get_meta("Stock Return Request").permissions
            if row.role in expected
        }
        self.assertEqual(permissions, expected)

    @staticmethod
    def create_request(delivery, invoice, quantity):
        data = load_delivery(delivery.name)
        data["items"][0]["requested_qty"] = quantity
        return frappe.get_doc({
            "doctype": "Stock Return Request",
            "delivery_note": delivery.name,
            "original_sales_invoice": invoice.name,
            "return_reason": "Recette StockRetour",
            **data,
        }).insert()

    @staticmethod
    def stock(item, warehouse):
        return flt(frappe.db.get_value("Bin", {"item_code": item, "warehouse": warehouse}, "actual_qty"))
