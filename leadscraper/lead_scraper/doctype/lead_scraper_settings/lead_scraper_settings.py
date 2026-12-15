# Copyright (c) 2026, Web-SEO-Consulting and contributors
# For license information, please see license.txt

from frappe.model.document import Document
from frappe.utils.password import get_decrypted_password


class LeadScraperSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		delay_between_requests: DF.Float
		block_at_limit: DF.Check
		google_api_key: DF.Password
		language: DF.Data | None
		max_results_per_city: DF.Int
		monthly_free_details: DF.Int
		monthly_free_text_search: DF.Int
		price_details_per_1000: DF.Float
		price_text_search_per_1000: DF.Float
		usage_warn_percent: DF.Percent
	# end: auto-generated types

	pass


def get_google_api_key() -> str:
	"""Gibt den entschluesselten Google Places API Key zurueck, oder "" wenn keiner gesetzt ist."""
	return get_decrypted_password(
		"Lead Scraper Settings", "Lead Scraper Settings", "google_api_key", raise_exception=False
	)
