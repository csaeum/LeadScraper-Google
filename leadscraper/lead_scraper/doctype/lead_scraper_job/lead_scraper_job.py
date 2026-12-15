# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

import frappe
from frappe.model.document import Document

from leadscraper.lead_scraper.google_places import SearchError, plan_city_searches


class LeadScraperJob(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		cycle_started_at: DF.Date | None
		daily_budget: DF.Float
		daily_limit: DF.Int
		enabled: DF.Check
		last_message: DF.SmallText | None
		last_run: DF.Data | None
		last_run_at: DF.Datetime | None
		leads_created_cycle: DF.Int
		leads_created_total: DF.Int
		next_repeat_at: DF.Date | None
		query: DF.Data
		regions: DF.Data
		repeat_weeks: DF.Int
		searchterm: DF.Data | None
		status: DF.Literal["Active", "Waiting", "Completed", "Exhausted"]
		target_leads: DF.Int
		variants: DF.SmallText | None
	# end: auto-generated types

	def validate(self) -> None:
		for fieldname in ("target_leads", "daily_limit", "repeat_weeks", "daily_budget"):
			if (self.get(fieldname) or 0) < 0:
				frappe.throw(f"{self.meta.get_label(fieldname)} darf nicht negativ sein.")

		# Fail early on a region/city filter that matches nothing, instead of a failing run every day.
		regions = [region.strip() for region in self.regions.split(",") if region.strip()]
		try:
			if not plan_city_searches(regions, searchterm=self.searchterm or None):
				frappe.throw(
					"Keine Stadt für diese Region und diesen Stadt-Filter gefunden. "
					"Ein Stadt-Filter ohne Platzhalter (*) muss dem Stadtnamen exakt entsprechen."
				)
		except SearchError as exc:
			frappe.throw(str(exc))

		if self.daily_budget and not self._prices_set():
			frappe.msgprint(
				"Für die Kostenschätzung sind in den Lead Scraper Settings keine Preise gepflegt. "
				"Das Tagesbudget greift erst, wenn dort Preise je 1.000 Abrufe stehen.",
				indicator="orange",
			)

	@staticmethod
	def _prices_set() -> bool:
		settings = "Lead Scraper Settings"
		return bool(
			frappe.utils.flt(frappe.db.get_single_value(settings, "price_text_search_per_1000"))
			or frappe.utils.flt(frappe.db.get_single_value(settings, "price_details_per_1000"))
		)
