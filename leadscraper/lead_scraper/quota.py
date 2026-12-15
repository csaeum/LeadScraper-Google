# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Monthly Google Places request counter, built from the `Lead Scraper Run` documents.

Local count only (runs started through this app); the Cloud Console is authoritative.
"""

from __future__ import annotations

from typing import Any

import frappe

from leadscraper.lead_scraper import usage
from leadscraper.lead_scraper.google_places import SearchError

SETTINGS = "Lead Scraper Settings"
# Defaults match the settings doctype; used when the Settings were never saved. The free
# allowances follow Google's per-SKU monthly caps (Text Search Pro 5,000, Place Details
# Enterprise 1,000) - check the current price list, Google changes these now and then.
DEFAULT_FREE_TEXT_SEARCH = 5000
DEFAULT_FREE_DETAILS = 1000
DEFAULT_WARN_PERCENT = 80


def _setting(settings: Any, fieldname: str, default: Any) -> Any:
	value = settings.get(fieldname)
	return default if value is None else value


def monthly_usage() -> dict[str, Any]:
	settings = frappe.get_single(SETTINGS)
	month_start = frappe.utils.get_first_day(frappe.utils.nowdate())
	totals = frappe.get_all(
		"Lead Scraper Run",
		filters=[["started_at", ">=", month_start]],
		fields=[
			{"SUM": "text_search_requests", "as": "text_search"},
			{"SUM": "details_requests", "as": "details"},
		],
	)[0]
	warn_percent = frappe.utils.cint(_setting(settings, "usage_warn_percent", DEFAULT_WARN_PERCENT))
	price_text = frappe.utils.flt(settings.get("price_text_search_per_1000"))
	price_details = frappe.utils.flt(settings.get("price_details_per_1000"))

	lines = [
		usage.evaluate(
			"text_search",
			"Text-Suche",
			frappe.utils.cint(totals.get("text_search")),
			frappe.utils.cint(_setting(settings, "monthly_free_text_search", DEFAULT_FREE_TEXT_SEARCH)),
			warn_percent,
			price_text,
		),
		usage.evaluate(
			"details",
			"Place Details",
			frappe.utils.cint(totals.get("details")),
			frappe.utils.cint(_setting(settings, "monthly_free_details", DEFAULT_FREE_DETAILS)),
			warn_percent,
			price_details,
		),
	]
	return {
		"month": month_start.strftime("%Y-%m"),
		"lines": [line.__dict__ for line in lines],
		"status": usage.overall_status(lines),
		"message": usage.describe(lines),
		"block_at_limit": bool(frappe.utils.cint(_setting(settings, "block_at_limit", 1))),
		"prices_missing": not (price_text or price_details),
		"estimated_cost": round(sum(line.estimated_cost for line in lines), 4),
	}


def ensure_monthly_quota() -> None:
	"""Raises SearchError if the monthly free allowance is used up and the settings say to stop."""
	result = monthly_usage()
	if result["status"] == usage.BLOCKED and result["block_at_limit"]:
		raise SearchError(
			f"Monatskontingent erreicht - {result['message']}. Kein neuer Lauf. "
			"Zum Fortfahren das Kontingent in den Lead Scraper Settings anpassen "
			"oder die Sperre abschalten."
		)
