/*
 * This file is part of LeadScraper-Google.
 *
 * (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
 *
 * This source file is subject to the GNU Affero General Public License v3
 * that is bundled with this source code in the file LICENSE.
 */

frappe.ui.form.on("Lead Scraper Search State", {
	refresh(frm) {
		if (frm.doc.status !== "Done") {
			return;
		}
		frm.add_custom_button(__("Wieder öffnen"), () => {
			frappe.call({
				method: "leadscraper.api.reopen_search_states",
				args: { names: [frm.doc.name] },
				callback() {
					frappe.show_alert({
						message: __("Stadt wird beim nächsten Lauf wieder durchsucht."),
						indicator: "green",
					});
					frm.reload_doc();
				},
			});
		});
	},
});
