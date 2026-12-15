"""Sync a scraped Google Places row into a Frappe CRM Lead.

Implements the decision tree from Projekt.md:

    In CRM bereits vorhanden (E-Mail ODER Firmenname)?
        JA -> FCRM Note "Erneut gefunden am TT.MM.JJJJ" anhaengen, kein Feld-Update
        NEIN:
            Hat Website?
                JA -> erreichbar? JA -> Impressum scannen, Lead anlegen
                                  NEIN -> "tote Website", ueberspringen
                NEIN -> hat E-Mail? JA -> ohne Website anlegen
                                    NEIN -> ueberspringen

Duplicate checks happen twice: once by organization name before the (network-bound)
website scan to avoid unnecessary work, and again by email afterwards, since the
email is usually only known once the Impressum has been scanned.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import frappe

from leadscraper.lead_scraper.region_names import region_name
from leadscraper.lead_scraper.website_scan import EMAIL_RE, WebsiteScan, parse_address, scan_website

COUNTRY_NAMES_DE = {
	"DE": "Deutschland",
	"AT": "Österreich",
	"CH": "Schweiz",
}

# Frappe's standard Country doctype uses English names as its primary key -
# distinct from COUNTRY_NAMES_DE above, which is only for the human-readable
# custom_country text field.
COUNTRY_NAMES_EN = {
	"DE": "Germany",
	"AT": "Austria",
	"CH": "Switzerland",
}


def ensure_lead_source(source_name: str) -> None:
	"""Creates the CRM Lead Source record if it doesn't exist yet."""
	if not frappe.db.exists("CRM Lead Source", source_name):
		frappe.get_doc({"doctype": "CRM Lead Source", "source_name": source_name}).insert(
			ignore_permissions=True
		)


def ensure_territory(country_display_name: str, region_display_name: str) -> None:
	"""Creates the Country -> Region CRM Territory hierarchy if missing.

	CRM Territory is a tree doctype with no single-root constraint, so each country
	is its own top-level group node. Assumes DE/AT/CH region display names don't
	collide with each other (true for the current region_names.py table)."""
	if not frappe.db.exists("CRM Territory", country_display_name):
		frappe.get_doc(
			{
				"doctype": "CRM Territory",
				"territory_name": country_display_name,
				"is_group": 1,
			}
		).insert(ignore_permissions=True)

	if not frappe.db.exists("CRM Territory", region_display_name):
		frappe.get_doc(
			{
				"doctype": "CRM Territory",
				"territory_name": region_display_name,
				"parent_crm_territory": country_display_name,
				"is_group": 0,
			}
		).insert(ignore_permissions=True)


def find_existing_lead(*, email: str = "", organization: str = "") -> str | None:
	"""Returns the name of an existing CRM Lead matching by email or organization."""
	if email:
		existing = frappe.db.exists("CRM Lead", {"email": email})
		if existing:
			return existing
	if organization:
		existing = frappe.db.exists("CRM Lead", {"organization": organization})
		if existing:
			return existing
	return None


def add_duplicate_note(lead_name: str) -> None:
	today = datetime.now().strftime("%d.%m.%Y")
	frappe.get_doc(
		{
			"doctype": "FCRM Note",
			"title": "Erneut gefunden",
			"content": f"Erneut gefunden am {today}",
			"reference_doctype": "CRM Lead",
			"reference_docname": lead_name,
		}
	).insert(ignore_permissions=True)


def mark_lead_closed(lead_name: str) -> None:
	"""A repeated search found the lead's business permanently closed: note + tag on the lead."""
	today = datetime.now().strftime("%d.%m.%Y")
	frappe.get_doc(
		{
			"doctype": "FCRM Note",
			"title": "Dauerhaft geschlossen",
			"content": f"Laut Google dauerhaft geschlossen (festgestellt am {today})",
			"reference_doctype": "CRM Lead",
			"reference_docname": lead_name,
		}
	).insert(ignore_permissions=True)
	assign_tags(lead_name, ["Geschlossen"])


def add_origin_note(lead_name: str, row: dict[str, Any], scan: WebsiteScan, query: str) -> None:
	"""Records how/why this lead was found. Tags aren't shown anywhere in the CRM
	frontend (it has no UI for generic Frappe tags), so this note is the only place
	a user actually sees the search context - keep it here even if tags are ever
	dropped."""
	today = datetime.now().strftime("%d.%m.%Y")
	region = " / ".join(part for part in (row.get("land", ""), row.get("bundesland", "")) if part)
	region_suffix = f" in {region}" if region else ""
	lines = [
		f"Gefunden am {today} über Google-Places-Suche zum Suchbegriff '{query}'{region_suffix}.",
	]
	if row.get("stadt"):
		lines.append(f"Stadt: {row['stadt']}")
	if scan.status == "no_website":
		lines.append("Keine Website hinterlegt (Google Places).")
	elif scan.status == "active":
		lines.append(f"Website-Scan: erreichbar{' (Impressum-E-Mail gefunden)' if scan.email else ''}.")
	if row.get("bewertung"):
		lines.append(
			f"Google-Bewertung: {row['bewertung']} ({row.get('anzahl_bewertungen', '?')} Rezensionen)"
		)
	if row.get("google_maps_url"):
		maps_url = row["google_maps_url"]
		# FCRM Note.content is a Text Editor (rich-text) field - a plain <a> tag renders
		# as a clickable link in the CRM Notes tab, same as the custom_google_maps_url
		# field but without relying on that field being visible anywhere in the CRM UI.
		lines.append(
			f'Google-Maps-Eintrag: <a href="{maps_url}" target="_blank" rel="noopener">{maps_url}</a>'
		)

	frappe.get_doc(
		{
			"doctype": "FCRM Note",
			"title": "Herkunft: Google Places",
			"content": "\n".join(lines),
			"reference_doctype": "CRM Lead",
			"reference_docname": lead_name,
		}
	).insert(ignore_permissions=True)


def create_lead_address(lead_name: str, organization: str, row: dict[str, Any]) -> str | None:
	"""Creates a real Address doc linked to the Lead via Dynamic Link - kept
	alongside the human-readable custom_address/custom_city/custom_country text
	fields (the CRM's own Vue frontend has no UI for showing linked Address
	records on a Lead, same gap as with generic Tags, so the text fields stay
	the visible copy). This structured Address is what later carries the data
	forward to the CRM Organization once a Lead is converted to a Deal - see
	link_organization_address(), which Frappe's own conversion doesn't do on
	its own (verified live: a converted Lead's new CRM Organization always has
	address=None, even though the source Lead had a full address).

	Returns None (without inserting anything) if the parsed address is missing
	any of Address's mandatory fields (address_line1/city/country) - never
	fudges placeholder values just to satisfy the doctype."""
	parsed = parse_address(row.get("adresse", ""))
	country = COUNTRY_NAMES_EN.get(row.get("land", ""))
	city = parsed["city"] or row.get("stadt", "")
	address_line1 = parsed["address1"]

	if not (address_line1 and city and country):
		return None

	address = frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": organization,
			"address_type": "Office",
			"address_line1": address_line1,
			"city": city,
			"pincode": parsed["zipcode"],
			"country": country,
			"links": [{"link_doctype": "CRM Lead", "link_name": lead_name}],
		}
	)
	address.insert(ignore_permissions=True)
	return address.name


def link_organization_address(organization_doc: Any, event: str | None = None) -> None:
	"""doc_events hook: CRM Organization -> after_insert.

	Frappe's own Lead-to-Deal conversion (crm.fcrm.doctype.crm_lead.crm_lead.
	CRMLead.create_organization()) creates the Organization but never carries
	an address over - copies only website/territory/industry/annual_revenue.
	If the CRM Lead this Organization was converted from has an Address we
	created during import (create_lead_address()), link that same Address doc
	to the new Organization too and set its address field, so the data
	collected at the Interessenten stage isn't silently lost the moment a
	human converts the Lead to a Deal.

	Runs for every newly inserted CRM Organization (including ones created
	manually by a user, not just ones from our leads) - a no-op whenever no
	matching Lead/Address is found, so that's harmless."""
	lead_name = frappe.db.get_value("CRM Lead", {"organization": organization_doc.organization_name}, "name")
	if not lead_name:
		return

	address_name = frappe.db.get_value(
		"Dynamic Link",
		{"link_doctype": "CRM Lead", "link_name": lead_name, "parenttype": "Address"},
		"parent",
	)
	if not address_name:
		return

	address = frappe.get_doc("Address", address_name)
	address.append("links", {"link_doctype": "CRM Organization", "link_name": organization_doc.name})
	address.save(ignore_permissions=True)

	organization_doc.db_set("address", address_name)


def tag_names_for(query: str, row: dict[str, Any]) -> list[str]:
	"""Search-term tag + country-code tag + region-code tag, deduplicated."""
	tags = [query, row.get("land", ""), row.get("bundesland", "")]
	seen: set[str] = set()
	unique: list[str] = []
	for tag in tags:
		tag = (tag or "").strip()
		if tag and tag not in seen:
			seen.add(tag)
			unique.append(tag)
	return unique


def assign_tags(lead_name: str, tags: list[str]) -> None:
	from frappe.desk.doctype.tag.tag import add_tag

	for tag in tags:
		add_tag(tag, "CRM Lead", lead_name)


def _as_float(value: Any) -> float | None:
	try:
		return float(value)
	except (TypeError, ValueError):
		return None


def split_person_name(name: str) -> tuple[str, str]:
	parts = [part for part in name.strip().split() if part]
	if len(parts) < 2:
		return name.strip(), ""
	return parts[0], " ".join(parts[1:])


def build_lead_fields(row: dict[str, Any], scan: WebsiteScan, source_name: str) -> dict[str, Any]:
	# first_name is mandatory on CRM Lead. Use the Impressum-scanned owner when we have
	# one, otherwise fall back to the organization name so lead creation never blocks
	# on missing public data (the common case for this data source).
	if scan.owner:
		first_name, last_name = split_person_name(scan.owner)
	else:
		first_name, last_name = row.get("name", "") or "Unbekannt", ""

	email = scan.email or row.get("email", "")
	if email and not EMAIL_RE.fullmatch(email):
		# Defense in depth: extract_email() already validates, but never let a
		# malformed email (any future data source, encoding edge case, ...) block
		# the whole row - drop it instead of crashing CRM Lead's own email validation.
		email = ""

	fields: dict[str, Any] = {
		"doctype": "CRM Lead",
		"organization": row.get("name", ""),
		"first_name": first_name,
		"last_name": last_name,
		"lead_name": scan.owner or "",
		"mobile_no": row.get("telefon", ""),
		"website": row.get("website", ""),
		"email": email,
		"source": source_name,
		"custom_google_maps_url": row.get("google_maps_url", ""),
		"custom_address": row.get("adresse", ""),
		"custom_city": row.get("stadt", ""),
		"custom_country": COUNTRY_NAMES_DE.get(row.get("land", ""), row.get("land", "")),
		"custom_google_place_id": row.get("place_id", ""),
	}
	if row.get("land") and row.get("bundesland"):
		fields["territory"] = region_name(row["land"], row["bundesland"])
	rating = _as_float(row.get("bewertung"))
	if rating is not None:
		fields["custom_google_rating"] = rating
	fields = {key: value for key, value in fields.items() if value not in (None, "")}
	fields["first_name"] = first_name  # mandatory: keep even if it fell back to "Unbekannt"
	return fields


def create_lead_from_row(
	row: dict[str, Any],
	scan: WebsiteScan,
	*,
	query: str,
	source_name: str = "Google Business",
) -> dict[str, Any]:
	website = (row.get("website") or "").strip()
	email = scan.email or (row.get("email") or "").strip()

	if website:
		if scan.status != "active":
			return {"result": "skipped", "reason": scan.reason or f"Tote Website ({scan.status})"}
	elif not email:
		return {"result": "skipped", "reason": "Weder Website noch E-Mail vorhanden"}

	ensure_lead_source(source_name)
	if row.get("land") and row.get("bundesland"):
		ensure_territory(
			COUNTRY_NAMES_DE.get(row["land"], row["land"]),
			region_name(row["land"], row["bundesland"]),
		)
	lead = frappe.get_doc(build_lead_fields(row, scan, source_name))
	lead.insert(ignore_permissions=True)
	assign_tags(lead.name, tag_names_for(query, row))
	add_origin_note(lead.name, row, scan, query)
	# The structured Address is a nice-to-have on top of the readable custom_* fields.
	# A failure here (e.g. no default Address Template on the site) must never abort
	# the import of the lead itself - roll back only the address part and log it.
	try:
		frappe.db.savepoint("lead_address")
		create_lead_address(lead.name, lead.organization, row)
	except Exception:
		frappe.db.rollback(save_point="lead_address")
		frappe.log_error(
			title=f"Lead Scraper: Address konnte nicht angelegt werden ({lead.name})",
			message=frappe.get_traceback(),
		)

	return {"result": "created", "lead_name": lead.name}


def sync_row(
	row: dict[str, Any],
	*,
	query: str,
	timeout: float = 12.0,
	source_name: str = "Google Business",
) -> dict[str, Any]:
	"""Full decision-tree entry point for a single scraped row."""
	organization = row.get("name", "")

	existing = find_existing_lead(organization=organization)
	if existing:
		add_duplicate_note(existing)
		return {"result": "duplicate", "lead_name": existing}

	website = (row.get("website") or "").strip()
	scan = (
		scan_website(website, timeout)
		if website
		else WebsiteScan(status="no_website", reason="No website URL")
	)

	if scan.email:
		existing = find_existing_lead(email=scan.email)
		if existing:
			add_duplicate_note(existing)
			return {"result": "duplicate", "lead_name": existing}

	return create_lead_from_row(row, scan, query=query, source_name=source_name)
