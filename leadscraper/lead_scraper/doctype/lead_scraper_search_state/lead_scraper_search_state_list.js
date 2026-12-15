/*
 * This file is part of LeadScraper-Google.
 *
 * (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
 *
 * This source file is subject to the GNU Affero General Public License v3
 * that is bundled with this source code in the file LICENSE.
 */

frappe.listview_settings["Lead Scraper Search State"] = {
	onload(listview) {
		listview.page.add_actions_menu_item(__("Wieder öffnen"), () => {
			const names = listview.get_checked_items(true);
			if (!names.length) {
				frappe.msgprint(__("Bitte mindestens einen Eintrag markieren."));
				return;
			}
			frappe.call({
				method: "leadscraper.api.reopen_search_states",
				args: { names },
				callback(r) {
					frappe.show_alert({
						message: __("{0} Einträge wieder geöffnet.", [r.message]),
						indicator: "green",
					});
					listview.refresh();
				},
			});
		});
	},
};
