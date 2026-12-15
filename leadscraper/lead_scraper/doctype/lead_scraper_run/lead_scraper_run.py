# Copyright (c) 2026, Web-SEO-Consulting and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class LeadScraperRun(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		api_requests_count: DF.Int
		cities_done: DF.Int
		cities_total: DF.Int
		current_city: DF.Data | None
		details_requests: DF.Int
		error_message: DF.SmallText | None
		estimated_cost: DF.Float
		finished_at: DF.Datetime | None
		job: DF.Data | None
		leads_created: DF.Int
		leads_duplicate: DF.Int
		leads_error: DF.Int
		leads_skipped: DF.Int
		limit_entries: DF.Int
		places_known_skipped: DF.Int
		query: DF.Data
		regions: DF.Data
		searchterm: DF.Data | None
		started_at: DF.Datetime | None
		text_search_requests: DF.Int
		status: DF.Literal["Queued", "Running", "Completed", "Failed"]
	# end: auto-generated types

	pass
