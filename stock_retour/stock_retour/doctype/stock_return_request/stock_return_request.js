const stockRetourCustomerService =
    "stock_retour.stock_retour.doctype.stock_return_request.customer_service";

function confirmStockRetour(message) {
    return new Promise((resolve) => {
        frappe.confirm(message, () => resolve(true), () => resolve(false));
    });
}

async function loadStockRetourLines(frm) {
    const deliveryNote = frm.doc.delivery_note;

    if (frm.doc.items?.length) {
        const accepted = await confirmStockRetour(
            __("Remplacer les lignes et les quantités actuellement saisies ?")
        );
        if (!accepted) return;
    }

    const { message } = await frappe.call({
        method: `${stockRetourCustomerService}.load_delivery`,
        args: { delivery_note: deliveryNote },
        freeze: true,
    });

    if (frm.doc.delivery_note !== deliveryNote) return;

    await frm.set_value({
        company: message.company,
        customer: message.customer,
    });

    frm.clear_table("items");
    for (const item of message.items) {
        frm.add_child("items", item);
    }
    frm.refresh_field("items");
}

async function decideStockRetour(frm, action, reason = "") {
    const { message } = await frappe.call({
        method: `${stockRetourCustomerService}.decide`,
        args: { name: frm.doc.name, action, reason },
        freeze: true,
    });

    await frm.reload_doc();
    frappe.show_alert({ message: __("Dossier {0}", [message.status]), indicator: "green" });
}

function promptStockRetourReason(frm, action, title) {
    frappe.prompt(
        [{ label: __("Motif"), fieldname: "reason", fieldtype: "Small Text", reqd: 1 }],
        ({ reason }) => decideStockRetour(frm, action, reason),
        title,
        __("Confirmer")
    );
}

frappe.ui.form.on("Stock Return Request", {
    delivery_note(frm) {
        frm.refresh();
    },

    refresh(frm) {
        const isDraft = !frm.doc.status || frm.doc.status === "Brouillon";
        const isSaved = !frm.is_new() && !frm.is_dirty();

        if (isDraft && frm.doc.delivery_note) {
            frm.add_custom_button(__("Charger les lignes"), () => loadStockRetourLines(frm));
        }

        if (isSaved && isDraft) {
            frm.add_custom_button(__("Autoriser"), async () => {
                if (await confirmStockRetour(__("Autoriser ce retour ?"))) {
                    await decideStockRetour(frm, "authorize");
                }
            });

            frm.add_custom_button(__("Refuser"), () => {
                promptStockRetourReason(frm, "refuse", __("Refuser le retour"));
            });
        }

        if (isSaved && frm.doc.status === "Autorisé" && !frm.doc.return_delivery_note) {
            frm.add_custom_button(__("Annuler le retour"), () => {
                promptStockRetourReason(frm, "cancel", __("Annuler le retour"));
            });
        }
    },
});


//  lebhir tache
