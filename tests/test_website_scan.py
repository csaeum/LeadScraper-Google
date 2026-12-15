# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Tests for the pure parts of website_scan (no Frappe, no network)."""

import pytest

from leadscraper.lead_scraper import website_scan
from leadscraper.lead_scraper.website_scan import (
	extract_owner_regex,
	extract_owner_via_ner,
	strip_salutation,
)


@pytest.mark.parametrize(
	("raw", "expected"),
	[
		("Herr Yildrim", "Yildrim"),
		("Frau Anna Beispiel", "Anna Beispiel"),
		("Herrn Max Mustermann", "Max Mustermann"),
		("Herr Dr. Müller", "Müller"),
		("Frau Prof. Dr. Anna Beispiel", "Anna Beispiel"),
		("Dipl.-Ing. Hans Meier", "Hans Meier"),
		("herr yildrim", "yildrim"),
		("Yildrim", "Yildrim"),
		("Herrmann Schmidt", "Herrmann Schmidt"),
		("Fraunhofer Müller", "Fraunhofer Müller"),
		("Herr", ""),
		("Frau Dr.", ""),
		("", ""),
	],
)
def test_strip_salutation(raw, expected):
	assert strip_salutation(raw) == expected


def test_regex_path_drops_salutation():
	html = "<html><body><p>Inhaber: Herr Yildrim</p><p>Telefon: 040 123</p></body></html>"
	assert extract_owner_regex(html) == "Yildrim"


def test_regex_path_drops_title_and_salutation_after_role():
	html = "<p>Geschäftsführerin: Frau Dr. Anna Beispiel, Musterstraße 1</p>"
	assert extract_owner_regex(html) == "Anna Beispiel"


def test_ner_path_drops_salutation(monkeypatch):
	class FakeResponse:
		def raise_for_status(self):
			pass

		def json(self):
			return {"persons": [{"name": "Herr Yildrim", "start": 9, "end": 21}]}

	monkeypatch.setattr(website_scan.requests, "post", lambda *args, **kwargs: FakeResponse())
	assert extract_owner_via_ner("<p>Inhaber: Herr Yildrim</p>") == "Yildrim"
