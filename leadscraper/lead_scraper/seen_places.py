# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Memory of already processed Google places and of finished (query, city) searches.

Why this exists: Google Places returns at most 60 hits per text search and a
run may be capped (e.g. 10 new leads per day). Without a memory every run
would start at hit 1 again and pay a Place Details request for hits it has
already handled. Two doctypes hold that memory:

- `Lead Scraper Seen Place`: one row per place_id that was fully processed.
  Seen places are skipped *before* the (billed) Place Details request.
- `Lead Scraper Search State`: one row per (query, country:region, city).
  A city is "Done" once every hit Google returned was processed in one run,
  and is then not searched again at all.

Every write commits immediately, so a run that dies half-way (killed worker,
power loss) keeps everything it already finished.
"""

from __future__ import annotations

from typing import Any

import frappe

SEEN_PLACE = "Lead Scraper Seen Place"
SEARCH_STATE = "Lead Scraper Search State"

# sync_row() result -> Seen Place "result". "error" is deliberately absent:
# a failed place must be retried by the next run, not remembered.
RESULT_MAP = {
	"created": "Created",
	"duplicate": "Duplicate",
	"skipped": "Skipped",
}


def is_seen(place_id: str) -> bool:
	return bool(place_id) and bool(frappe.db.exists(SEEN_PLACE, place_id))


def mark_seen(
	place_id: str,
	*,
	result: str,
	company_name: str = "",
	lead_name: str = "",
	query: str = "",
	city: str = "",
	run_name: str = "",
) -> None:
	"""Upserts a Seen Place row (result is already the doctype's Select value)."""
	if not place_id:
		return
	now = frappe.utils.now_datetime()
	if frappe.db.exists(SEEN_PLACE, place_id):
		frappe.db.set_value(
			SEEN_PLACE,
			place_id,
			{"last_seen": now, "result": result, "lead_name": lead_name or None},
			update_modified=False,
		)
	else:
		frappe.get_doc(
			{
				"doctype": SEEN_PLACE,
				"place_id": place_id,
				"company_name": company_name,
				"result": result,
				"lead_name": lead_name,
				"query": query,
				"city": city,
				"run_name": run_name,
				"first_seen": now,
				"last_seen": now,
			}
		).insert(ignore_permissions=True)
	frappe.db.commit()


def mark_known_closed(place_id: str) -> str | None:
	"""Records that a known place is permanently closed now. Returns the name of its CRM Lead
	(or "" if it had none) the first time, None if it was already marked closed or is unknown."""
	if not frappe.db.exists(SEEN_PLACE, place_id):
		return None
	if frappe.db.get_value(SEEN_PLACE, place_id, "result") == "Closed":
		return None
	lead_name = frappe.db.get_value(SEEN_PLACE, place_id, "lead_name") or ""
	frappe.db.set_value(
		SEEN_PLACE,
		place_id,
		{"result": "Closed", "last_seen": frappe.utils.now_datetime()},
		update_modified=False,
	)
	frappe.db.commit()
	return lead_name


def build_state_key(query: str, country: str, region_code: str, city: str, variant: str = "") -> str:
	# The plain city search has no variant suffix, so keys of earlier runs stay valid.
	key = f"{query.strip()}|{country}:{region_code}|{city}"
	if variant.strip():
		key += f"|{variant.strip()}"
	return key.casefold()


def state_key(query: str, region: Any, city: str, variant: str = "") -> str:
	return build_state_key(query, region.country, region.code, city, variant)


def is_city_done(query: str, region: Any, city: str, variant: str = "") -> bool:
	return frappe.db.get_value(SEARCH_STATE, state_key(query, region, city, variant), "status") == "Done"


def save_city_state(
	query: str,
	region: Any,
	city: str,
	*,
	done: bool,
	places_total: int,
	run_name: str = "",
	variant: str = "",
) -> None:
	key = state_key(query, region, city, variant)
	values = {
		"status": "Done" if done else "Open",
		"places_total": places_total,
		"last_run_name": run_name,
		"last_run_at": frappe.utils.now_datetime(),
	}
	if frappe.db.exists(SEARCH_STATE, key):
		frappe.db.set_value(SEARCH_STATE, key, values, update_modified=False)
	else:
		frappe.get_doc(
			{
				"doctype": SEARCH_STATE,
				"state_key": key,
				"query": query,
				"region": f"{region.country}:{region.code}",
				"city": city,
				"variant": variant.strip(),
				**values,
			}
		).insert(ignore_permissions=True)
	frappe.db.commit()


def backfill_place_ids(query: str, regions: list[str], *, searchterm: str | None = None) -> dict[str, Any]:
	"""One-off: assigns place_ids to leads that were imported before this memory
	existed. Runs only the Text Search (no Place Details) and matches the hits
	to existing CRM Leads by organization name; the matches get
	`custom_google_place_id` and a Seen Place row. Search State is not touched,
	so the city stays searchable normally afterwards."""
	from leadscraper.lead_scraper.google_places import (
		display_name,
		load_search_config,
		plan_city_searches,
		text_search,
	)

	config = load_search_config()
	summary: dict[str, Any] = {"matched": 0, "unmatched": [], "requests": 0}
	for region, city in plan_city_searches(regions, searchterm=searchterm):
		for place in text_search(query, city, region, config):
			place_id = place.get("id", "")
			name = display_name(place)
			lead_name = frappe.db.get_value("CRM Lead", {"organization": name}, "name") if name else None
			if not (place_id and lead_name):
				continue
			frappe.db.set_value(
				"CRM Lead", lead_name, "custom_google_place_id", place_id, update_modified=False
			)
			mark_seen(
				place_id,
				result="Created",
				company_name=name,
				lead_name=lead_name,
				query=query,
				city=city,
			)
			summary["matched"] += 1
	summary["requests"] = config.request_counter.count
	frappe.db.commit()
	return summary


def reopen_states(names: list[str]) -> int:
	"""Sets the given Search State rows back to "Open" so the next run searches
	those cities again. Seen Place rows stay untouched, so known places still
	cost no Place Details request - only the text search is repeated. Returns
	how many rows were actually changed."""
	changed = 0
	for name in names:
		if frappe.db.get_value(SEARCH_STATE, name, "status") == "Done":
			frappe.db.set_value(SEARCH_STATE, name, "status", "Open")
			changed += 1
	return changed
