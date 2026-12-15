"""Search leads via the Google Places API.

Ported from the standalone wsc_py_leadscraper project's search_leads.py.
CSV I/O and CLI argument parsing were removed - this module returns plain
lead dicts so callers (tasks.py, commands.py) can pipe them directly into
crm_lead_sync.py without a CSV round-trip. Configuration now comes from the
Lead Scraper Settings doctype instead of config.json.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timezone
from pathlib import Path
from typing import Any

import frappe
import requests

from leadscraper.lead_scraper.region_resolver import (
	RegionResolutionError,
	ResolvedRegion,
	resolve_regions,
)

TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
DETAILS_URL = "https://places.googleapis.com/v1/places"
# Only Pro-SKU fields here: the highest-priced requested field decides the SKU of the whole
# request, and rating/userRatingCount are Enterprise fields (1,000 free calls per month instead
# of 5,000). The rating comes from place_details() anyway - see DETAILS_FIELD_MASK.
TEXT_SEARCH_FIELD_MASK = ",".join(
	[
		"places.id",
		"places.displayName",
		"places.formattedAddress",
		"places.businessStatus",
		"nextPageToken",
	]
)
DETAILS_FIELD_MASK = ",".join(
	[
		"id",
		"displayName",
		"formattedAddress",
		"nationalPhoneNumber",
		"internationalPhoneNumber",
		"websiteUri",
		"businessStatus",
		"rating",
		"userRatingCount",
		"googleMapsUri",
	]
)
LEAD_FIELDS = [
	"place_id",
	"name",
	"adresse",
	"telefon",
	"website",
	"business_status",
	"bewertung",
	"anzahl_bewertungen",
	"google_maps_url",
	"land",
	"bundesland",
	"stadt",
	"gefunden_am",
]


class ApiRequestCounter:
	"""Mutable counter for actual Google Places API requests made during one
	run - incremented at the two central call sites (text_search/place_details),
	so it's exact regardless of how many places/pages a search touches. Counted
	per kind because Google bills and caps text searches and place details
	separately."""

	def __init__(self) -> None:
		self.text_search = 0
		self.details = 0

	@property
	def count(self) -> int:
		return self.text_search + self.details

	def increment(self, kind: str = "text_search") -> None:
		if kind == "details":
			self.details += 1
		else:
			self.text_search += 1


@dataclass(frozen=True)
class SearchConfig:
	api_key: str
	language: str
	max_results_per_city: int
	delay_between_requests: float
	request_counter: ApiRequestCounter = field(default_factory=ApiRequestCounter)


class SearchError(RuntimeError):
	pass


def default_regions_dir() -> Path:
	"""Path to the regions/ data bundled with this app."""
	return Path(frappe.get_app_path("leadscraper", "lead_scraper", "regions"))


def load_search_config() -> SearchConfig:
	"""Reads Google API key and search defaults from Lead Scraper Settings."""
	from leadscraper.lead_scraper.doctype.lead_scraper_settings.lead_scraper_settings import (
		get_google_api_key,
	)

	settings = frappe.get_single("Lead Scraper Settings")
	api_key = get_google_api_key()
	if not api_key:
		raise SearchError("Kein Google API Key in Lead Scraper Settings hinterlegt.")

	return SearchConfig(
		api_key=api_key,
		language=settings.language or "de",
		max_results_per_city=settings.max_results_per_city or 100,
		delay_between_requests=settings.delay_between_requests or 0.5,
	)


def city_matches(city: str, searchterm: str | None) -> bool:
	if not searchterm:
		return True
	import fnmatch

	return fnmatch.fnmatchcase(city.casefold(), searchterm.casefold())


def iter_region_cities(
	regions: Iterable[ResolvedRegion],
	limit_cities: int | None,
	searchterm: str | None = None,
) -> Iterable[tuple[ResolvedRegion, str]]:
	for region in regions:
		cities = [city for city in region.cities if city_matches(city, searchterm)]
		cities = cities[:limit_cities] if limit_cities is not None else cities
		for city in cities:
			yield region, city


def google_headers(api_key: str, field_mask: str) -> dict[str, str]:
	return {
		"Content-Type": "application/json",
		"X-Goog-Api-Key": api_key,
		"X-Goog-FieldMask": field_mask,
	}


def parse_google_error(response: requests.Response) -> str:
	try:
		payload = response.json()
	except ValueError:
		return response.text
	error = payload.get("error", {})
	message = error.get("message") or payload.get("message") or response.text
	status = error.get("status") or response.status_code
	return f"{status}: {message}"


def raise_for_google_error(response: requests.Response) -> None:
	"""Turns an HTTP error from Google into a SearchError. HTTP 429 means a quota (typically
	the daily limit set in the Cloud Console) is used up: say so plainly, so the run shows a
	clear reason instead of a bare status code."""
	if response.status_code == 429:
		raise SearchError(
			"Google-Tageslimit (Quota) erreicht, der Lauf wird abgebrochen. "
			"Limits in der Cloud Console prüfen, am nächsten Tag geht es weiter. "
			f"Antwort von Google: {parse_google_error(response)}"
		)
	if response.status_code >= 400:
		raise SearchError(f"Google Places request failed with status {parse_google_error(response)}")


def google_post(url: str, api_key: str, field_mask: str, payload: dict[str, Any]) -> dict[str, Any]:
	response = requests.post(url, headers=google_headers(api_key, field_mask), json=payload, timeout=30)
	raise_for_google_error(response)
	return response.json()


def google_get(url: str, api_key: str, field_mask: str, params: dict[str, Any]) -> dict[str, Any]:
	response = requests.get(url, headers=google_headers(api_key, field_mask), params=params, timeout=30)
	raise_for_google_error(response)
	return response.json()


def build_text_query(query: str, city: str, region_name: str, variant: str = "") -> str:
	"""Text of one Google text search; a variant (postcode, district) narrows the city."""
	return " ".join(part for part in (query, variant, city, region_name) if part)


def text_search(
	query: str,
	city: str,
	region: ResolvedRegion,
	config: SearchConfig,
	variant: str = "",
) -> list[dict[str, Any]]:
	results: list[dict[str, Any]] = []
	next_page_token: str | None = None

	while len(results) < config.max_results_per_city:
		page_size = min(20, config.max_results_per_city - len(results))
		payload = {
			"textQuery": build_text_query(query, city, region.name, variant),
			"languageCode": config.language,
			"pageSize": page_size,
		}
		if next_page_token:
			# Google requires a short wait before next_page_token becomes valid.
			time.sleep(max(config.delay_between_requests, 2.0))
			payload["pageToken"] = next_page_token

		response_payload = google_post(TEXT_SEARCH_URL, config.api_key, TEXT_SEARCH_FIELD_MASK, payload)
		config.request_counter.increment("text_search")
		page_results = response_payload.get("places", [])
		results.extend(page_results)
		next_page_token = response_payload.get("nextPageToken")

		if not next_page_token:
			break
		if len(results) >= config.max_results_per_city:
			break

		time.sleep(config.delay_between_requests)

	return results[: config.max_results_per_city]


def place_details(place_id: str, config: SearchConfig) -> dict[str, Any]:
	details = google_get(
		f"{DETAILS_URL}/{place_id}",
		config.api_key,
		DETAILS_FIELD_MASK,
		{"languageCode": config.language},
	)
	config.request_counter.increment("details")
	return details


def display_name(place: dict[str, Any]) -> str:
	value = place.get("displayName")
	if isinstance(value, dict):
		return str(value.get("text", ""))
	return str(value or "")


def lead_from_place(
	place: dict[str, Any],
	details: dict[str, Any],
	region: ResolvedRegion,
	city: str,
	found_at: str,
) -> dict[str, Any]:
	phone = details.get("nationalPhoneNumber") or details.get("internationalPhoneNumber") or ""
	return {
		"place_id": details.get("id") or place.get("id", ""),
		"name": display_name(details) or display_name(place),
		"adresse": details.get("formattedAddress") or place.get("formattedAddress", ""),
		"telefon": phone,
		"website": details.get("websiteUri", ""),
		"business_status": details.get("businessStatus") or place.get("businessStatus", ""),
		"bewertung": details.get("rating", ""),
		"anzahl_bewertungen": details.get("userRatingCount", ""),
		"google_maps_url": details.get("googleMapsUri", ""),
		"land": region.country,
		"bundesland": region.code,
		"stadt": city,
		"gefunden_am": found_at,
	}


def search_leads(
	query: str,
	regions: list[str],
	*,
	config: SearchConfig | None = None,
	regions_dir: Path | None = None,
	limit_cities: int | None = None,
	searchterm: str | None = None,
	progress_callback: Any = None,
	on_row: Callable[[dict[str, Any]], bool] | None = None,
	skip_city: Callable[[ResolvedRegion, str, str], bool] | None = None,
	is_seen: Callable[[str], bool] | None = None,
	on_closed: Callable[[str, str, str], None] | None = None,
	on_city_finished: Callable[[ResolvedRegion, str, int, bool, str], None] | None = None,
	variants: list[str] | None = None,
	on_known_closed: Callable[[str, str, str], None] | None = None,
) -> list[dict[str, Any]]:
	"""Searches Google Places for `query` across the given regions.

	`regions` accepts the same tokens as the old CLI: country codes (DE/AT/CH),
	region codes (BY/NRW/ZH/...), aliases (NW) and qualified codes (DE:SH).

	`on_row`, if given, is called immediately after each row is found (before
	moving on to the next place/city) - e.g. to import it right away instead of
	waiting for the whole region to finish. If it returns True, the search
	stops immediately (no further Google calls) - used to stop once a caller-
	side "entries created" budget is reached.

	Resumable searches (see seen_places.py), all optional:
	- `variants`: extra search terms per city (postcode, district). Google caps one text
	  search at 60 hits, so each variant is searched in addition to the plain city search
	  and tracked on its own (the variant is the last argument of the callbacks
	  `skip_city` and `on_city_finished`; "" is the plain search).
	- `skip_city(region, city, variant)`: True -> that search is finished, no Google call at all.
	- `is_seen(place_id)`: True -> the place was handled in an earlier run and is
	  skipped *before* the billed Place Details request.
	- `on_closed(place_id, name, city)`: a permanently closed place was dropped.
	- `on_known_closed(place_id, name, city)`: a place from the memory is reported as
	  permanently closed by the text search itself - a repeated search spots closures of
	  known places without any Place Details request.
	- `on_city_finished(region, city, places_total, completed, variant)`: `completed` is
	  False if on_row stopped the search inside this city.
	"""
	config = config or load_search_config()
	try:
		resolved = resolve_regions(regions, regions_dir or default_regions_dir())
	except RegionResolutionError as exc:
		raise SearchError(str(exc)) from exc

	city_pairs = list(iter_region_cities(resolved, limit_cities, searchterm))
	found_at = datetime.now(UTC).isoformat(timespec="seconds")
	rows: list[dict[str, Any]] = []
	seen_place_ids: set[str] = set()

	for index, (region, city) in enumerate(city_pairs, start=1):
		if progress_callback:
			progress_callback(index, len(city_pairs), query, city, region)

		stop = False
		for variant in search_variants(variants):
			if skip_city and skip_city(region, city, variant):
				continue

			places = text_search(query, city, region, config, variant)
			stop = False
			for place in places:
				place_id = place.get("id")
				if not place_id or place_id in seen_place_ids:
					continue
				seen_place_ids.add(place_id)
				if is_seen and is_seen(place_id):
					if on_known_closed and place.get("businessStatus") == "CLOSED_PERMANENTLY":
						on_known_closed(place_id, display_name(place), city)
					continue
				if place.get("businessStatus") == "CLOSED_PERMANENTLY":
					if on_closed:
						on_closed(place_id, display_name(place), city)
					continue

				details = place_details(place_id, config)
				if details.get("businessStatus") == "CLOSED_PERMANENTLY":
					if on_closed:
						on_closed(place_id, display_name(place), city)
					continue
				row = lead_from_place(place, details, region, city, found_at)
				rows.append(row)
				time.sleep(config.delay_between_requests)

				if on_row and on_row(row):
					stop = True
					break

			if on_city_finished:
				on_city_finished(region, city, len(places), not stop, variant)
			time.sleep(config.delay_between_requests)
			if stop:
				break
		if stop:
			break

	return rows


def search_variants(variants: list[str] | None) -> list[str]:
	"""The plain city search ("") followed by the cleaned, de-duplicated variants."""
	result = [""]
	for variant in variants or []:
		cleaned = " ".join(variant.split())
		if cleaned and cleaned.casefold() not in {item.casefold() for item in result}:
			result.append(cleaned)
	return result


def plan_city_searches(
	regions: list[str],
	*,
	regions_dir: Path | None = None,
	limit_cities: int | None = None,
	searchterm: str | None = None,
) -> list[tuple[ResolvedRegion, str]]:
	"""Resolves regions/cities without calling Google - used for --dry-run."""
	try:
		resolved = resolve_regions(regions, regions_dir or default_regions_dir())
	except RegionResolutionError as exc:
		raise SearchError(str(exc)) from exc
	return list(iter_region_cities(resolved, limit_cities, searchterm))
