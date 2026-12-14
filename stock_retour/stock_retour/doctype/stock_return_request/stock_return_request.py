import frappe
from frappe import _
from frappe.model.document import Document

from .customer_service import DRAFT, get_delivery, validate_draft


class StockReturnRequest(Document):
    def on_trash(self):
        if self.status != DRAFT:
            frappe.throw(_("Seul un brouillon StockRetour peut être supprimé."))

    def validate(self):
        if self.flags.stock_return_workflow:
            return

        previous = self.get_doc_before_save()
        if previous and previous.status != DRAFT:
            frappe.throw(_("Utilise les actions du dossier après le brouillon."))

        if self.status != DRAFT:
            frappe.throw(_("Utilise les boutons du formulaire pour changer le statut."))

        protected_fields = (
            self.return_delivery_note,
            self.stock_transfer,
            self.credit_note,
            self.decision_reason,
            self.quarantine_location,
            self.receipts,
            self.awaiting_credit_since,
        )
        if any(protected_fields):
            frappe.throw(_("Les références et décisions sont renseignées par le workflow."))

        for row in self.items:
            if row.approved_qty or row.received_qty or row.resellable_qty or row.quarantine_qty:
                frappe.throw(
                    _("Ligne {0} : seule la quantité demandée est saisissable au brouillon.")
                    .format(row.idx)
                )

        if not self.delivery_note or not self.original_sales_invoice:
            frappe.throw(_("Sélectionne la livraison et la facture d’origine."))

        validate_draft(self, get_delivery(self.delivery_note))