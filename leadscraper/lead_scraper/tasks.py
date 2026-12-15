"""Orchestrates a lead-scraping run: search Google Places, then sync each
result into CRM Lead via crm_lead_sync.sync_row.

Split into search_leads (google_places.py) + import_rows (this module) so the
CLI can either run both in one shot (`bench leadscraper run`) or do a
search -> review -> import two-phase workflow (`bench leadscraper search
--output` then `bench leadscraper import --input`).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import frappe

from leadscraper.lead_scraper import quota, run_tracking, seen_places
from leadscraper.lead_scraper.crm_lead_sync import mark_lead_closed, sync_row
from leadscraper.lead_scraper.google_places import (
	SearchError,
	load_search_config,
	plan_city_searches,
	search_leads,
)

ProgressCallback = Callable[[int, int, dict[str, Any]], None]


def import_rows(
	rows: list[dict[str, Any]],
	*,
	query: str,
	timeout: float = 12.0,
	source_name: str = "Google Business",
	progress_callback: ProgressCallback | None = None,
) -> dict[str, Any]:
	"""Syncs every row into CRM Lead, tolerating per-row errors."""
	summary: dict[str, Any] = {
		"query": query,
		"total": len(rows),
		"created": 0,
		"duplicate": 0,
		"skipped": 0,
		"error": 0,
		"details": [],
	}

	for index, row in enumerate(rows, start=1):
		if progress_callback:
			progress_callback(index, len(rows), row)
		try:
			result = sync_row(row, query=query, timeout=timeout, source_name=source_name)
		except Exception as exc:
			frappe.log_error(title="LeadScraper: sync_row failed", message=frappe.get_traceback())
			result = {"result": "error", "reason": str(exc)}

		summary[result["result"]] = summary.get(result["result"], 0) + 1
		summary["details"].append({"name": row.get("name", ""), **result})

	frappe.db.commit()
	return summary


def run(
	query: str,
	regions: list[str],
	*,
	limit_cities: int | None = None,
	searchterm: str | None = None,
	limit_entries: int | None = None,
	timeout: float = 12.0,
	source_name: str = "Google Business",
	progress_callback: ProgressCallback | None = None,
	run_name: str | None = None,
	max_cost: float | None = None,
	variants: list[str] | None = None,
) -> dict[str, Any]:
	"""Searches Google Places for `query` in `regions` and imports each result
	immediately (city by city), instead of searching the whole region first and
	importing afterwards. This is what makes `limit_entries` (max *created*
	CRM leads, not max raw Google results) actually stop the run early once
	reached, rather than always exhausting the whole region regardless of how
	many leads were requested.

	If `run_name` names an existing `Lead Scraper Run` doc, progress (cities
	done, current city, lead counts, API request count/estimated cost) is
	written there live as the run proceeds - see run_tracking.py. Any
	exception marks that doc "Failed" with the error message before
	re-raising, so it never sits stuck on "Running" if something goes wrong in
	our own code (a worker process being killed outright is a separate,
	unhandled case - see Projekt.md).

	`max_cost` (EUR, estimated from the request counters and the prices in the Settings)
	stops the run after the lead that reaches it; used by search jobs for the daily budget.

	`variants` are extra search terms per city (postcode, district) so a big city yields more
	than Google's 60 hits per search; each variant keeps its own search state.

	A repeated search also notices known places that Google now reports as permanently
	closed (text search data only, no extra billed request): the Seen Place becomes
	"Closed" and the CRM Lead gets a note and the tag "Geschlossen".
	"""
	summary: dict[str, Any] = {
		"query": query,
		"total": 0,
		"created": 0,
		"duplicate": 0,
		"skipped": 0,
		"error": 0,
		"details": [],
	}

	try:
		config = load_search_config()
		quota.ensure_monthly_quota()
		price_text_search = price_details = 0.0
		known_skipped = {"count": 0}

		def usage_fields() -> dict[str, Any]:
			counter = config.request_counter
			return {
				"api_requests_count": counter.count,
				"text_search_requests": counter.text_search,
				"details_requests": counter.details,
				"places_known_skipped": known_skipped["count"],
				"estimated_cost": round(
					counter.text_search * price_text_search / 1000 + counter.details * price_details / 1000,
					4,
				),
			}

		# Resolved unconditionally (cheap, no API calls) so a searchterm/region
		# combination that matches zero cities fails loudly instead of silently
		# "completing" with all-zero counts - a real gap found via a live test:
		# a typo'd city filter with no wildcard matched nothing, and the run
		# still showed "Completed" with no indication anything was wrong.
		city_pairs = plan_city_searches(regions, limit_cities=limit_cities, searchterm=searchterm)
		if not city_pairs:
			filter_note = f" mit Stadt-Filter '{searchterm}'" if searchterm else ""
			raise SearchError(
				f"Keine Stadt in Region(en) '{', '.join(regions)}' gefunden{filter_note}. "
				"Stadt-Filter ohne Platzhalter (*) muss dem Stadtnamen exakt entsprechen."
			)

		if run_name:
			price_text_search = frappe.utils.flt(
				frappe.db.get_single_value("Lead Scraper Settings", "price_text_search_per_1000")
			)
			price_details = frappe.utils.flt(
				frappe.db.get_single_value("Lead Scraper Settings", "price_details_per_1000")
			)
			run_tracking.mark_started(run_name, cities_total=len(city_pairs))

		# A city only counts as finished if none of its places failed (errors are
		# not remembered, so the next run retries them) - see seen_places.py.
		city_state = {"city": "", "had_error": False}

		def on_city_progress(index: int, total: int, _query: str, city: str, region: Any) -> None:
			city_state["city"] = city
			city_state["had_error"] = False
			if run_name:
				run_tracking.update_progress(
					run_name,
					cities_done=index,
					current_city=city,
					**usage_fields(),
				)

		def on_row(row: dict[str, Any]) -> bool:
			index = summary["total"] + 1
			summary["total"] = index
			if progress_callback:
				progress_callback(index, index, row)
			try:
				result = sync_row(row, query=query, timeout=timeout, source_name=source_name)
			except Exception as exc:
				frappe.log_error(title="LeadScraper: sync_row failed", message=frappe.get_traceback())
				result = {"result": "error", "reason": str(exc)}

			summary[result["result"]] = summary.get(result["result"], 0) + 1
			summary["details"].append({"name": row.get("name", ""), **result})

			if result["result"] in seen_places.RESULT_MAP:
				seen_places.mark_seen(
					row.get("place_id", ""),
					result=seen_places.RESULT_MAP[result["result"]],
					company_name=row.get("name", ""),
					lead_name=result.get("lead_name", ""),
					query=query,
					city=row.get("stadt", ""),
					run_name=run_name or "",
				)
			else:
				city_state["had_error"] = True

			if run_name:
				run_tracking.update_progress(
					run_name,
					leads_created=summary["created"],
					leads_duplicate=summary["duplicate"],
					leads_skipped=summary["skipped"],
					leads_error=summary["error"],
					**usage_fields(),
				)

			limit_reached = bool(limit_entries) and summary["created"] >= limit_entries
			budget_reached = bool(max_cost) and usage_fields()["estimated_cost"] >= max_cost
			return limit_reached or budget_reached

		def on_closed(place_id: str, name: str, city: str) -> None:
			seen_places.mark_seen(
				place_id,
				result="Closed",
				company_name=name,
				query=query,
				city=city,
				run_name=run_name or "",
			)

		def on_known_closed(place_id: str, _name: str, _city: str) -> None:
			lead_name = seen_places.mark_known_closed(place_id)
			if lead_name is None:
				return
			summary["known_closed"] = summary.get("known_closed", 0) + 1
			if lead_name:
				try:
					mark_lead_closed(lead_name)
					frappe.db.commit()
				except Exception:
					frappe.log_error(
						title="LeadScraper: mark_lead_closed failed", message=frappe.get_traceback()
					)

		def is_seen(place_id: str) -> bool:
			seen = seen_places.is_seen(place_id)
			if seen:
				known_skipped["count"] += 1
			return seen

		def on_city_finished(
			region: Any, city: str, places_total: int, completed: bool, variant: str
		) -> None:
			if run_name:
				run_tracking.update_progress(run_name, **usage_fields())
			seen_places.save_city_state(
				query,
				region,
				city,
				done=completed and not city_state["had_error"],
				places_total=places_total,
				run_name=run_name or "",
				variant=variant,
			)

		search_leads(
			query,
			regions,
			config=config,
			limit_cities=limit_cities,
			searchterm=searchterm,
			progress_callback=on_city_progress,
			on_row=on_row,
			skip_city=lambda region, city, variant: seen_places.is_city_done(query, region, city, variant),
			is_seen=is_seen,
			on_closed=on_closed,
			on_city_finished=on_city_finished,
			variants=variants,
			on_known_closed=on_known_closed,
		)
	except Exception as exc:
		if run_name:
			run_tracking.mark_finished(run_name, status="Failed", error_message=str(exc))
		raise

	if run_name:
		run_tracking.mark_finished(run_name, status="Completed")

	return summary


def enqueue_run(
	query: str,
	regions: list[str],
	**kwargs: Any,
) -> str:
	"""Queues a run() call on the long-running job queue (for a future UI trigger)."""
	job = frappe.enqueue(
		run,
		queue="long",
		timeout=6 * 60 * 60,
		job_name=f"leadscraper-run-{query}",
		query=query,
		regions=regions,
		**kwargs,
	)
	return job.id
