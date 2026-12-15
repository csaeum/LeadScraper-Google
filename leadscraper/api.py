"""Whitelisted entry points for the CRM UI (Lead Scraper Settings button)."""

from __future__ import annotations

import frappe

from leadscraper.lead_scraper import jobs, quota, region_browser, run_tracking, seen_places
from leadscraper.lead_scraper.google_places import SearchError
from leadscraper.lead_scraper.tasks import enqueue_run


@frappe.whitelist()
def list_countries() -> list[dict[str, str]]:
	return region_browser.list_countries()


@frappe.whitelist()
def list_regions(country: str) -> list[dict[str, str]]:
	return region_browser.list_regions(country)


@frappe.whitelist()
def list_cities(country: str, region: str) -> list[str]:
	return region_browser.list_cities(country, region)


@frappe.whitelist()
def enqueue_search(
	query: str,
	regions: str,
	searchterm: str | None = None,
	limit_entries: str | int | None = None,
) -> dict[str, str]:
	"""Queues a leadscraper run from the CRM UI.

	`regions` is a comma-separated string (as entered in the dialog), e.g. "BY,NRW" or "DE".
	`searchterm` narrows the search to a single city (exact name or wildcard, e.g. "K*").
	`limit_entries` caps how many leads are actually *created* in CRM - from that one city
	if `searchterm` is given, or across the whole region otherwise. Empty = no cap.

	Creates a `Lead Scraper Run` doc up front so the caller (the CRM UI dialog) can navigate
	straight to its live status page. Returns {"job_id": ..., "run_name": ...}.
	"""
	region_list = [region.strip() for region in regions.split(",") if region.strip()]
	if not query or not query.strip():
		frappe.throw("Suchbegriff darf nicht leer sein.")
	if not region_list:
		frappe.throw("Mindestens eine Region angeben (z.B. BY oder DE).")

	try:
		quota.ensure_monthly_quota()
	except SearchError as exc:
		frappe.throw(str(exc))

	query = query.strip()
	limit_entries_int = frappe.utils.cint(limit_entries) or None
	run_name = run_tracking.create_run(
		query, region_list, searchterm=searchterm, limit_entries=limit_entries_int
	)
	job_id = enqueue_run(
		query,
		region_list,
		searchterm=searchterm,
		limit_entries=limit_entries_int,
		run_name=run_name,
	)
	return {"job_id": job_id, "run_name": run_name}


@frappe.whitelist()
def get_search_state(query: str, country: str, region: str, city: str) -> dict[str, str]:
	"""Status of one (query, region, city) search, for the hint in the search dialog.
	Returns {} if that city was never searched with this query."""
	frappe.only_for("System Manager")
	name = seen_places.build_state_key(query, country, region, city)
	status = frappe.db.get_value(seen_places.SEARCH_STATE, name, "status")
	return {"name": name, "status": status} if status else {}


@frappe.whitelist()
def reopen_search_states(names: str | list[str]) -> int:
	"""Sets finished (Done) search states back to Open. `names` is a list or a JSON
	string of Lead Scraper Search State names. Returns the number of changed rows."""
	frappe.only_for("System Manager")
	name_list = frappe.parse_json(names) if isinstance(names, str) else names
	if not isinstance(name_list, list):
		name_list = [name_list]
	return seen_places.reopen_states([str(name) for name in name_list])


@frappe.whitelist()
def get_monthly_usage() -> dict:
	"""Request count of the current month per call type vs. the free allowance (local count)."""
	frappe.only_for("System Manager")
	return quota.monthly_usage()


@frappe.whitelist()
def run_search_job(name: str) -> str:
	"""Queues today's run of a search job right now (same rules as the daily scheduler)."""
	frappe.only_for("System Manager")
	jobs.enqueue_job(name)
	return name


@frappe.whitelist()
def restart_search_job(name: str) -> int:
	"""Starts a new cycle of a finished or waiting job: reopens its cities and resets the
	cycle counter. Returns how many finished cities were reopened."""
	frappe.only_for("System Manager")
	return jobs.start_new_cycle(frappe.get_doc(jobs.JOB, name))
