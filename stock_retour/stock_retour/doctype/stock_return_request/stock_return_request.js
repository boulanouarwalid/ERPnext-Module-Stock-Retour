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

const stockRetourWarehouse =
    "stock_retour.stock_retour.doctype.stock_return_request.warehouse";

function openStockRetourQuantityDialog(frm, mode) {
    const isReceipt = mode === "receive";
    const rows = frm.doc.items || [];

    const fields = rows.map((row, index) => {
        const limit = isReceipt ? row.approved_qty : row.received_qty;
        return {
            label: __("{0} — {1} (maximum : {2})", [row.idx, row.item_code, limit]),
            fieldname: `qty_${index}`,
            fieldtype: "Int",
            default: isReceipt ? limit : 0,
        };
    });

    const dialog = new frappe.ui.Dialog({
        title: isReceipt
            ? __("Réceptionner en quarantaine")
            : __("Saisir les quantités revendables"),
        fields,
        primary_action_label: isReceipt ? __("Réceptionner") : __("Valider le contrôle"),

        async primary_action(values) {
            const quantities = Object.fromEntries(
                rows.map((row, index) => [row.name, values[`qty_${index}`] ?? 0])
            );

            const method = isReceipt ? "receive_in_quarantine" : "validate_inspection";
            const button = dialog.get_primary_btn();
            button.prop("disabled", true);

            try {
                const { message } = await frappe.call({
                    method: `${stockRetourWarehouse}.${method}`,
                    args: { name: frm.doc.name, quantities },
                    freeze: true,
                });

                dialog.hide();
                await frm.reload_doc();

                const reference = isReceipt
                    ? message.return_delivery_note
                    : message.stock_transfer;

                frappe.show_alert({
                    message: reference
                        ? __("Document validé : {0}", [reference])
                        : __("Contrôle validé. Tous les articles restent en quarantaine."),
                    indicator: "green",
                });
            } finally {
                button.prop("disabled", false);
            }
        },
    });

    dialog.show();
}

frappe.ui.form.on("Stock Return Request", {
    refresh(frm) {
        const canUseWarehouse =
            frappe.session.user === "Administrator" ||
            frappe.user_roles.includes("Stock Retour Magasin");

        if (!canUseWarehouse || frm.is_new() || frm.is_dirty()) return;

        if (frm.doc.status === "Autorisé" && !frm.doc.return_delivery_note) {
            frm.add_custom_button(__("Réceptionner en quarantaine"), () => {
                openStockRetourQuantityDialog(frm, "receive");
            });
        }

        if (frm.doc.status === "Réceptionné" && frm.doc.return_delivery_note) {
            frm.add_custom_button(__("Valider le contrôle"), () => {
                openStockRetourQuantityDialog(frm, "inspect");
            });
        }
    },
});
