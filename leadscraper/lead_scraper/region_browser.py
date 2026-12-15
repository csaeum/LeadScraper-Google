"""Reads country/region/city options for the CRM UI's cascading search dialog
directly from the regions/*.json files - the same single source of truth
already used by region_resolver.py and google_places.py. No separate import
into a doctype, so there is no second copy of this data to keep in sync.
"""

from __future__ import annotations

from leadscraper.lead_scraper.crm_lead_sync import COUNTRY_NAMES_DE
from leadscraper.lead_scraper.google_places import default_regions_dir
from leadscraper.lead_scraper.region_resolver import RegionResolutionError, load_region_file


def list_countries() -> list[dict[str, str]]:
	return [{"value": code, "label": name} for code, name in COUNTRY_NAMES_DE.items()]


def list_regions(country: str) -> list[dict[str, str]]:
	"""Every region file under regions/<country>/, as {"value": code, "label": name},
	sorted by label for a nice dropdown."""
	country_dir = default_regions_dir() / country.strip().upper()
	if not country_dir.exists():
		return []

	regions = []
	for path in sorted(country_dir.glob("*.json")):
		try:
			region = load_region_file(path)
		except RegionResolutionError:
			continue
		regions.append({"value": region.code, "label": region.name})

	return sorted(regions, key=lambda entry: entry["label"])


def list_cities(country: str, region: str) -> list[str]:
	"""The staedte list of one region file, alphabetically sorted."""
	path = default_regions_dir() / country.strip().upper() / f"{region.strip().upper()}.json"
	try:
		resolved = load_region_file(path)
	except RegionResolutionError:
		return []

	return sorted(resolved.cities)
