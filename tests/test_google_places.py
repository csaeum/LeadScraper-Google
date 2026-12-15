# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Tests for the request counter and Google error handling in google_places."""

import pytest

from leadscraper.lead_scraper.google_places import (
	ApiRequestCounter,
	SearchError,
	build_text_query,
	raise_for_google_error,
	search_variants,
)


class FakeResponse:
	def __init__(self, status_code, payload=None):
		self.status_code = status_code
		self._payload = payload or {}
		self.text = str(self._payload)

	def json(self):
		return self._payload


def test_counter_counts_per_kind_and_in_total():
	counter = ApiRequestCounter()
	counter.increment("text_search")
	counter.increment("details")
	counter.increment("details")
	assert (counter.text_search, counter.details, counter.count) == (1, 2, 3)


def test_quota_error_gets_a_clear_message():
	response = FakeResponse(429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}})
	with pytest.raises(SearchError) as exc_info:
		raise_for_google_error(response)
	message = str(exc_info.value)
	assert "Tageslimit" in message
	assert "RESOURCE_EXHAUSTED" in message


def test_other_http_errors_keep_the_generic_message():
	response = FakeResponse(403, {"error": {"status": "PERMISSION_DENIED", "message": "Key not allowed"}})
	with pytest.raises(SearchError, match="PERMISSION_DENIED"):
		raise_for_google_error(response)


def test_success_does_not_raise():
	raise_for_google_error(FakeResponse(200))


def test_variants_always_start_with_the_plain_city_search():
	assert search_variants(None) == [""]
	assert search_variants([]) == [""]


def test_variants_are_cleaned_and_deduplicated():
	assert search_variants(["  80331 ", "", "Schwabing", "80331", "schwabing"]) == ["", "80331", "Schwabing"]


def test_text_query_places_the_variant_after_the_search_term():
	assert build_text_query("Polsterei", "München", "Bayern") == "Polsterei München Bayern"
	assert build_text_query("Polsterei", "München", "Bayern", "80331") == "Polsterei 80331 München Bayern"


def test_search_leads_searches_each_variant_and_skips_known_places(monkeypatch):
	from types import SimpleNamespace

	from leadscraper.lead_scraper import google_places

	region = SimpleNamespace(country="DE", code="BY", name="Bayern")
	hits = {"": ["a", "b"], "80331": ["b", "c"]}
	searched, finished = [], []
	monkeypatch.setattr(google_places, "default_regions_dir", lambda: None)
	monkeypatch.setattr(google_places, "resolve_regions", lambda *_: [region])
	monkeypatch.setattr(google_places, "iter_region_cities", lambda *_: [(region, "München")])
	monkeypatch.setattr(google_places, "time", SimpleNamespace(sleep=lambda _s: None))
	monkeypatch.setattr(
		google_places,
		"text_search",
		lambda query, city, reg, config, variant="": (
			searched.append(variant) or [{"id": place_id} for place_id in hits[variant]]
		),
	)
	monkeypatch.setattr(google_places, "place_details", lambda place_id, config: {"id": place_id})

	rows = google_places.search_leads(
		"Polsterei",
		["BY"],
		config=SimpleNamespace(delay_between_requests=0),
		variants=["80331"],
		on_city_finished=lambda *args: finished.append(args[2:]),
	)

	assert searched == ["", "80331"]
	# "b" is returned by both searches but imported once.
	assert [row["place_id"] for row in rows] == ["a", "b", "c"]
	assert finished == [(2, True, ""), (2, True, "80331")]


def test_known_closed_place_is_reported_without_details_request(monkeypatch):
	from types import SimpleNamespace

	from leadscraper.lead_scraper import google_places

	region = SimpleNamespace(country="DE", code="BY", name="Bayern")
	places = [
		{"id": "known-closed", "businessStatus": "CLOSED_PERMANENTLY", "displayName": {"text": "Alt"}},
		{"id": "known-open", "businessStatus": "OPERATIONAL"},
	]
	closed, detail_calls = [], []
	monkeypatch.setattr(google_places, "default_regions_dir", lambda: None)
	monkeypatch.setattr(google_places, "resolve_regions", lambda *_: [region])
	monkeypatch.setattr(google_places, "iter_region_cities", lambda *_: [(region, "München")])
	monkeypatch.setattr(google_places, "time", SimpleNamespace(sleep=lambda _s: None))
	monkeypatch.setattr(google_places, "text_search", lambda *args, **kwargs: places)
	monkeypatch.setattr(google_places, "place_details", lambda *args: detail_calls.append(args))

	rows = google_places.search_leads(
		"Polsterei",
		["BY"],
		config=SimpleNamespace(delay_between_requests=0),
		is_seen=lambda place_id: True,
		on_known_closed=lambda *args: closed.append(args),
	)

	assert rows == []
	assert detail_calls == []
	assert closed == [("known-closed", "Alt", "München")]
