"""Validate a lead's website and scan its Impressum page for contact data.

Ported from the standalone wsc_py_leadscraper project's import_leads.py.
Everything Mautic-specific (MauticClient, contact field/tag mapping, CSV
result writing) was removed - only the pure website-scanning logic remains.
CRM-Lead-specific field mapping lives in crm_lead_sync.py instead.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

import requests

EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
MAILTO_RE = re.compile(r"mailto:([^?'\"#>\s]+)", re.IGNORECASE)
LINK_RE = re.compile(r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.IGNORECASE | re.DOTALL)
IMPRINT_KEYWORDS = ("impressum", "imprint", "kontakt", "contact", "ueber-uns", "über-uns")
# Requires a capital letter to immediately follow the keyword (after an optional
# colon/whitespace) - same structural check extract_owner_regex() already uses.
# Without this, generic GDPR boilerplate like "...ob sich wirklich der Inhaber
# der angegebenen E-Mail-Adresse..." (found on nearly every German
# Datenschutzerklärung, unrelated to the site's actual owner) would count as a
# valid anchor too.
OWNER_ROLE_ANCHOR_RE = re.compile(
	r"(?:Inhaber|Inhaberin|Geschäftsführer|Geschäftsführerin|Vertreten durch)\s*:?\s*(?=[A-ZÄÖÜ])"
)
# Leading salutations/titles an Impressum puts in front of the owner's name ("Inhaber: Herr
# Yildrim"). They are not part of the name, so they are cut off for both the regex and the
# NER path. Matched case-insensitively and only at the very start, repeated for combinations
# like "Herr Dr. Müller".
LEADING_SALUTATION_RE = re.compile(
	r"^(?:(?:Herrn|Herr|Frau|Dr|Prof|Dipl|Mag|Ing)\b\.?(?:-[A-Za-zÄÖÜäöü]+\.?)?\s+)+",
	re.IGNORECASE,
)
TRAILING_FIELD_LABELS_RE = re.compile(
	r"\b(?:Telefon|Tel\.?|E-Mail|Email|Internet|Website|Registergericht|USt|Adresse)\b"
)
# Docker Compose service name from frappe-crm-erp - internal implementation detail,
# not a user-facing setting (see Projekt.md / plan for the ner-service mini-service).
NER_SERVICE_URL = "http://ner-service:8500/extract-persons"
# spaCy's de_core_news_sm model tags plenty of ordinary capitalized German nouns
# (every German noun is capitalized) as PERSON, especially in dense GDPR/cookie
# boilerplate text (verified against real Impressum pages: "Cookies", "Person",
# "Behörde", "Erstellers", ... were all tagged as PERSON). "solmecke" covers
# Christian Solmecke, a German lawyer whose name appears in the attribution line
# of a Datenschutzerklärung template used by many small-business sites - a real
# person, but never the site's own owner, so it belongs on this list too.
OWNER_NER_BLOCKLIST = frozenset(
	{
		"cookie",
		"cookies",
		"person",
		"behörde",
		"einrichtung",
		"datenschutz",
		"datenschutzerklärung",
		"datenrichtlinie",
		"datenübertragungen",
		"ersteller",
		"erstellers",
		"downloads",
		"adklicks",
		"adimpressions",
		"instagram",
		"facebook",
		"google",
		"youtube",
		"widerspricht",
		"widerspruch",
		"deaktiviert",
		"unterseite",
		"nutzer",
		"nutzern",
		"kenntnis",
		"consent",
		"website",
		"impressum",
		"kontakt",
		"telefon",
		"solmecke",
	}
)


def _is_ner_boilerplate(name: str) -> bool:
	lowered = name.strip().lower()
	if lowered in OWNER_NER_BLOCKLIST:
		return True
	return any(word in OWNER_NER_BLOCKLIST for word in lowered.split())


@dataclass(frozen=True)
class WebsiteScan:
	status: str
	email: str = ""
	imprint_url: str = ""
	owner: str = ""
	reason: str = ""


def normalize_url(url: str) -> str:
	url = url.strip()
	if not url:
		return ""
	if not urlparse(url).scheme:
		return f"https://{url}"
	return url


def clean_text(value: Any) -> str:
	return html.unescape(str(value or "")).strip()


def fetch_url(session: requests.Session, url: str, timeout: float) -> requests.Response:
	return session.get(
		url,
		timeout=timeout,
		headers={"User-Agent": "leadscraper/1.0 (+website validation)"},
		allow_redirects=True,
	)


def text_from_html(content: str) -> str:
	# Tags become newlines rather than spaces: keeps paragraph/line boundaries so
	# downstream extraction (owner name regex, NER) doesn't merge unrelated fields
	# (name, address, phone, ...) into a single span once markup is gone.
	content = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "\n", content)
	content = re.sub(r"(?s)<[^>]+>", "\n", content)
	content = html.unescape(content)
	content = re.sub(r"[ \t]+", " ", content)
	content = re.sub(r"\n\s*\n+", "\n", content)
	return content.strip()


def extract_email(content: str) -> str:
	mailto_match = MAILTO_RE.search(content)
	if mailto_match:
		# mailto hrefs can contain HTML entities (e.g. "&amp;" for a literal "&", or
		# obfuscated "&#64;" for "@"). Unescape and validate the whole candidate before
		# trusting it - an un-decoded entity would otherwise reach frappe.get_doc(...).insert()
		# as a bogus email and blow up the entire row with InvalidEmailAddressError.
		candidate = html.unescape(mailto_match.group(1).strip())
		if EMAIL_RE.fullmatch(candidate):
			return candidate
	text = html.unescape(content).replace("[at]", "@").replace("(at)", "@").replace(" at ", "@")
	match = EMAIL_RE.search(text)
	return match.group(0) if match else ""


def _strip_trailing_field_labels(name: str) -> str:
	"""Cuts off a candidate name at the next field label (Telefon, E-Mail, ...).
	Impressum text sometimes puts a field label on the same line as the name
	(no comma/newline between them), so both the regex and NER extraction paths
	can otherwise swallow the next field's label into the name."""
	return TRAILING_FIELD_LABELS_RE.split(name)[0].strip(" :-,")


def strip_salutation(name: str) -> str:
	"""Removes leading salutations/titles (Herr, Frau, Dr., Prof., ...) from an owner name.
	Returns "" if nothing but a salutation is left."""
	stripped = LEADING_SALUTATION_RE.sub("", name.strip()).strip()
	# A bare "Herr" has no trailing whitespace for the pattern above, so check what is left
	# once more (with a space appended): nothing but a salutation means no name at all.
	return "" if LEADING_SALUTATION_RE.fullmatch(stripped + " ") else stripped


def extract_owner_regex(content: str) -> str:
	text = text_from_html(content)
	patterns = (
		r"(?:Inhaber|Inhaberin|Geschäftsführer|Geschäftsführerin|Vertreten durch)\s*:?\s*([A-ZÄÖÜ][^,;\n]{3,80})",
	)
	for pattern in patterns:
		match = re.search(pattern, text)
		if match:
			return strip_salutation(_strip_trailing_field_labels(match.group(1).strip()))[:128]
	return ""


def extract_owner_via_ner(content: str, timeout: float = 3.0) -> str:
	"""Asks the ner-service mini-container for PERSON entities and picks the one
	closest to a role keyword (Inhaber/Geschäftsführer/...), among those that
	don't look like GDPR/cookie-boilerplate noise (see OWNER_NER_BLOCKLIST).
	Returns "" on any failure (service down, timeout, no persons found, only
	boilerplate candidates) so the caller can fall back to the regex - never
	raises."""
	text = text_from_html(content)
	if not text.strip():
		return ""

	keyword_positions = [match.start() for match in OWNER_ROLE_ANCHOR_RE.finditer(text)]
	if not keyword_positions:
		return ""

	try:
		# The NER service runs in the same private Docker network (no TLS inside it, not exposed publicly).
		# nosemgrep: python.lang.security.audit.insecure-transport.requests.request-with-http.request-with-http
		response = requests.post(NER_SERVICE_URL, json={"text": text}, timeout=timeout)
		response.raise_for_status()
		persons = response.json().get("persons", [])
	except (requests.RequestException, ValueError):
		return ""

	candidates = [person for person in persons if not _is_ner_boilerplate(person["name"])]
	if not candidates:
		return ""

	closest = min(
		candidates,
		key=lambda person: min(abs(person["start"] - pos) for pos in keyword_positions),
	)
	# spaCy's entity span can still run across a line break we inserted in
	# text_from_html (e.g. name on one line, street address on the next) - a name
	# never legitimately contains a newline, so cut there first.
	name = strip_salutation(_strip_trailing_field_labels(closest["name"].split("\n")[0].strip()))
	if not name or _is_ner_boilerplate(name):
		return ""
	return name[:128]


def extract_owner(content: str) -> str:
	"""Facade: the regex is structurally strict (only ever returns empty or a
	real match, never garbage - see extract_owner_regex()), so it goes first.
	The spaCy-based ner-service is only consulted as a second opinion when the
	regex found nothing, filtered through the same structural keyword anchor
	plus a boilerplate blocklist - same defense-in-depth pattern as
	extract_email()."""
	owner = extract_owner_regex(content)
	if owner:
		return owner
	return extract_owner_via_ner(content)


def parse_address(address: str) -> dict[str, str]:
	address = clean_text(address)
	parts = [part.strip() for part in address.split(",") if part.strip()]
	parsed = {
		"address1": parts[0] if parts else address.strip(),
		"zipcode": "",
		"city": "",
		"country": "",
	}

	if parts:
		parsed["country"] = parts[-1]
	for part in parts[1:]:
		match = re.search(r"\b(\d{4,5})\s+(.+)$", part)
		if match:
			parsed["zipcode"] = match.group(1)
			parsed["city"] = match.group(2).strip()
			break
	return parsed


def find_imprint_urls(base_url: str, content: str) -> list[str]:
	candidates: list[str] = []
	for href, label in LINK_RE.findall(content):
		searchable = f"{href} {text_from_html(label)}".lower()
		if any(keyword in searchable for keyword in IMPRINT_KEYWORDS):
			candidates.append(urljoin(base_url, html.unescape(href)))

	for path in ("/impressum", "/imprint", "/kontakt", "/contact", "/ueber-uns", "/über-uns"):
		candidates.append(urljoin(base_url, path))

	seen: set[str] = set()
	unique: list[str] = []
	for url in candidates:
		if url not in seen:
			seen.add(url)
			unique.append(url)
	return unique[:8]


def scan_website(url: str, timeout: float = 12.0) -> WebsiteScan:
	"""Fetches `url`, then always also checks likely Impressum pages - even if the
	homepage itself already had a contact email (very common in footers).

	Previously this returned as soon as *any* email was found, which in practice
	almost always meant the homepage, and the actual Impressum page (where the
	owner/Geschäftsführer name lives) was never visited at all. Impressum data
	takes priority over homepage data for both fields when both exist (see
	Projekt.md); the homepage is only used as a fallback (for either field) if
	no Impressum candidate yields one - some small one-page sites put the whole
	Impressum directly on the homepage instead of a separate page.

	Status is one of: no_website, unreachable, dead, active.
	"""
	website = normalize_url(url)
	if not website:
		return WebsiteScan(status="no_website", reason="No website URL")

	session = requests.Session()
	try:
		response = fetch_url(session, website, timeout)
	except requests.RequestException as exc:
		return WebsiteScan(status="unreachable", reason=str(exc))

	if response.status_code >= 400:
		return WebsiteScan(status="dead", reason=f"HTTP {response.status_code}")

	content_type = response.headers.get("content-type", "")
	homepage_content = response.text if "text" in content_type or "html" in content_type else ""
	homepage_email = extract_email(homepage_content) if homepage_content else ""

	imprint_email = ""
	imprint_owner = ""
	imprint_url = ""

	for candidate_url in find_imprint_urls(response.url, homepage_content):
		if imprint_email and imprint_owner:
			break  # both already found - no need to fetch further candidates
		try:
			imprint_response = fetch_url(session, candidate_url, timeout)
		except requests.RequestException:
			continue
		if imprint_response.status_code >= 400:
			continue
		candidate_content = imprint_response.text
		if not imprint_email:
			candidate_email = extract_email(candidate_content)
			if candidate_email:
				imprint_email = candidate_email
				imprint_url = imprint_response.url
		if not imprint_owner:
			candidate_owner = extract_owner(candidate_content)
			if candidate_owner:
				imprint_owner = candidate_owner
				imprint_url = imprint_response.url

	email = imprint_email or homepage_email
	owner = imprint_owner or (extract_owner(homepage_content) if homepage_content else "")

	if not email:
		return WebsiteScan(
			status="active", owner=owner, imprint_url=imprint_url or response.url, reason="No email found"
		)

	return WebsiteScan(status="active", email=email, imprint_url=imprint_url or response.url, owner=owner)
