/*
 * This file is part of LeadScraper-Google.
 *
 * (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
 *
 * This source file is subject to the GNU Affero General Public License v3
 * that is bundled with this source code in the file LICENSE.
 */

frappe.ui.form.on("Lead Scraper Job", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		if (frm.doc.enabled && ["Active", "Waiting"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Jetzt ausführen"), () => {
				frappe.call({
					method: "leadscraper.api.run_search_job",
					args: { name: frm.doc.name },
					freeze: true,
					callback() {
						frappe.show_alert({
							message: __("Der Lauf wurde eingereiht. Den Stand zeigen Lead Scraper Run und diese Seite."),
							indicator: "green",
						});
					},
				});
			});
		}

		if (["Waiting", "Completed", "Exhausted"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Neuen Durchlauf starten"), () => {
				frappe.confirm(
					__("Die Städte dieses Auftrags werden wieder geöffnet und der Zähler des Durchlaufs wird auf 0 gesetzt. Fortfahren?"),
					() => {
						frappe.call({
							method: "leadscraper.api.restart_search_job",
							args: { name: frm.doc.name },
							freeze: true,
							callback(r) {
								frappe.show_alert({
									message: __("{0} Stadt/Städte wieder geöffnet.", [r.message]),
									indicator: "green",
								});
								frm.reload_doc();
							},
						});
					}
				);
			});
		}

		frm.add_custom_button(__("Läufe anzeigen"), () => {
			frappe.set_route("List", "Lead Scraper Run", { job: frm.doc.name });
		});
	},
});
