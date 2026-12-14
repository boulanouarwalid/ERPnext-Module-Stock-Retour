frappe.query_reports["Stock Retour Dossiers en Attente"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Société"),
            fieldtype: "Link",
            options: "Company",
        },
        {
            fieldname: "customer",
            label: __("Client"),
            fieldtype: "Link",
            options: "Customer",
        },
    ],
};