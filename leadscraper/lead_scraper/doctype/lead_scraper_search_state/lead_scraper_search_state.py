# Copyright (c) 2026, Web-SEO-Consulting and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class LeadScraperSearchState(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		city: DF.Data | None
		last_run_at: DF.Datetime | None
		last_run_name: DF.Data | None
		places_total: DF.Int
		query: DF.Data | None
		region: DF.Data | None
		state_key: DF.Data
		variant: DF.Data | None
		status: DF.Literal["Open", "Done"]
	# end: auto-generated types

	pass
