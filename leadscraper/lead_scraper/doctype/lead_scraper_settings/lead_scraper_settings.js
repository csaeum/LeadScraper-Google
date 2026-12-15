// Copyright (c) 2026, Web-SEO-Consulting and contributors
// For license information, please see license.txt

frappe.ui.form.on("Lead Scraper Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Leads suchen"), () => {
			show_search_dialog(frm);
		});
		render_usage(frm);
	},
});

// Shows this month's request count per call type against the free allowance. The count is
// local (runs started through this app); the Google Cloud Console stays authoritative.
function render_usage(frm) {
	const field = frm.get_field("usage_html");
	if (!field) {
		return;
	}
	frappe.call({
		method: "leadscraper.api.get_monthly_usage",
		callback(r) {
			const usage = r.message;
			if (!usage) {
				return;
			}
			const colors = { ok: "green", warn: "orange", blocked: "red" };
			const rows = usage.lines
				.map(
					(line) => `<tr>
						<td>${__(line.label)}</td>
						<td style="text-align: right;">${line.used} / ${line.free}</td>
						<td style="text-align: right;">${line.percent} %</td>
						<td><span class="indicator-pill ${colors[line.status]}">${line.status}</span></td>
						<td style="text-align: right;">${format_currency(line.estimated_cost, "EUR")}</td>
					</tr>`
				)
				.join("");
			const price_hint = usage.prices_missing
				? `<p class="text-muted small">${__("Preise je 1.000 Abrufe sind nicht gepflegt, die Kostenschätzung zeigt deshalb 0 EUR.")}</p>`
				: "";
			field.$wrapper.html(
				`<p><b>${__("Monat")} ${usage.month}</b></p>
				<table class="table table-bordered table-sm">
					<thead><tr>
						<th>${__("Aufruf-Art")}</th>
						<th style="text-align: right;">${__("Abrufe / Gratis")}</th>
						<th style="text-align: right;">${__("Anteil")}</th>
						<th>${__("Status")}</th>
						<th style="text-align: right;">${__("Geschätzte Kosten darüber")}</th>
					</tr></thead>
					<tbody>${rows}</tbody>
				</table>
				${price_hint}
				<p class="text-muted small">${__("Lokale Zählung der über diese App gestarteten Läufe. Maßgeblich bleibt die Abrechnung in der Google Cloud Console.")}</p>`
			);
		},
	});
}

function show_search_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Google-Places-Suche starten"),
		fields: [
			{
				fieldname: "query",
				fieldtype: "Data",
				label: __("Suchbegriff"),
				reqd: 1,
				description: __("z.B. Polsterei"),
				onchange: () => update_done_hint(dialog),
			},
			{
				fieldname: "country",
				fieldtype: "Select",
				label: __("Land"),
				reqd: 1,
				options: [],
				onchange: () => update_region_options(dialog),
			},
			{
				fieldname: "region",
				fieldtype: "Autocomplete",
				label: __("Region (Bundesland/Kanton)"),
				description: __("Leer lassen = ganzes Land durchsuchen."),
				options: [],
				onchange: () => update_city_options(dialog),
			},
			{
				fieldname: "city",
				fieldtype: "Autocomplete",
				label: __("Landkreis/Stadt"),
				description: __("Leer lassen = ganze Region durchsuchen."),
				options: [],
				onchange: () => update_done_hint(dialog),
			},
			{
				fieldname: "done_hint",
				fieldtype: "HTML",
			},
			{
				fieldname: "limit_entries",
				fieldtype: "Int",
				label: __("Max. Eintraege pro Suchlauf"),
				description: __(
					"Begrenzt, wie viele Leads tatsaechlich im CRM angelegt werden - bezogen auf den oben gewaehlten Landkreis/Stadt, oder auf die ganze Region/das ganze Land, falls nichts gewaehlt ist. Leer lassen = alle vorhandenen Eintraege ausschoepfen."
				),
			},
		],
		primary_action_label: __("Suche starten"),
		primary_action(values) {
			if (!values.country) {
				frappe.msgprint(__("Bitte ein Land waehlen."));
				return;
			}
			// Check this month's usage first: block, or ask for confirmation above the warning threshold.
			frappe.call({
				method: "leadscraper.api.get_monthly_usage",
				callback(r) {
					const usage = r.message || {};
					if (usage.status === "blocked" && usage.block_at_limit) {
						frappe.msgprint({
							title: __("Monatskontingent erreicht"),
							indicator: "red",
							message: usage.message,
						});
					} else if (usage.status === "warn" || usage.status === "blocked") {
						frappe.confirm(`${usage.message}<br><br>${__("Trotzdem starten?")}`, () =>
							start_search(dialog, values)
						);
					} else {
						start_search(dialog, values);
					}
				},
			});
		},
	});

	frappe.call({
		method: "leadscraper.api.list_countries",
		callback(r) {
			const countries = r.message || [];
			dialog.set_df_property("country", "options", countries);
			if (countries.length) {
				dialog.set_value("country", countries[0].value);
				update_region_options(dialog);
			}
		},
	});

	dialog.show();
}

function update_region_options(dialog) {
	const country = dialog.get_value("country");
	dialog.set_value("region", "");
	dialog.set_value("city", "");
	dialog.get_field("city").set_data([]);

	if (!country) {
		dialog.get_field("region").set_data([]);
		return;
	}

	frappe.call({
		method: "leadscraper.api.list_regions",
		args: { country },
		callback(r) {
			dialog.get_field("region").set_data(r.message || []);
		},
	});
}

function update_city_options(dialog) {
	const country = dialog.get_value("country");
	const region = dialog.get_value("region");
	dialog.set_value("city", "");

	if (!country || !region) {
		dialog.get_field("city").set_data([]);
		return;
	}

	frappe.call({
		method: "leadscraper.api.list_cities",
		args: { country, region },
		callback(r) {
			dialog.get_field("city").set_data(r.message || []);
		},
	});
}

// Warns if the chosen city was already searched completely (state "Done"): such a city
// is skipped by the next run, so without this hint the run would silently do nothing.
function update_done_hint(dialog) {
	const wrapper = dialog.fields_dict.done_hint.$wrapper;

	const values = dialog.get_values(true) || {};
	if (!values.query || !values.country || !values.region || !values.city) {
		wrapper.empty().removeData("state-name");
		return;
	}

	frappe.call({
		method: "leadscraper.api.get_search_state",
		args: {
			query: values.query,
			country: values.country,
			region: values.region,
			city: values.city,
		},
		callback(r) {
			const state = r.message || {};
			if (state.status !== "Done") {
				wrapper.empty().removeData("state-name");
				return;
			}
			// Clicking the button blurs the city field and fires onchange again; re-rendering
			// the same hint would replace the button under the pointer and swallow the click.
			if (wrapper.data("state-name") === state.name) {
				return;
			}
			wrapper.data("state-name", state.name);
			wrapper.html(
				`<div class="alert alert-warning" style="margin-bottom: 0;">
					${__("Diese Stadt wurde mit diesem Suchbegriff schon vollständig durchsucht. Ein Lauf würde nichts abrufen.")}
					<button type="button" class="btn btn-xs btn-default reopen-state" style="margin-left: 8px;">
						${__("Wieder öffnen")}
					</button>
				</div>`
			);
			wrapper.find(".reopen-state").on("click", () => {
				frappe.call({
					method: "leadscraper.api.reopen_search_states",
					args: { names: [state.name] },
					callback() {
						wrapper.empty().removeData("state-name");
						frappe.show_alert({ message: __("Stadt wieder geöffnet."), indicator: "green" });
					},
				});
			});
		},
	});
}

function start_search(dialog, values) {
	const regions_value = values.region ? `${values.country}:${values.region}` : values.country;

	frappe.call({
		method: "leadscraper.api.enqueue_search",
		args: {
			query: values.query,
			regions: regions_value,
			searchterm: values.city,
			limit_entries: values.limit_entries,
		},
		freeze: true,
		freeze_message: __("Suche wird eingereiht..."),
		callback(r) {
			dialog.hide();
			frappe.set_route("Form", "Lead Scraper Run", r.message.run_name);
		},
	});
}
