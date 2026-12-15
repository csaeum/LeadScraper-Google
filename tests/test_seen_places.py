# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Tests for the seen-places memory (Merkliste) and the search state, on the in-memory fake db."""

from types import SimpleNamespace

from leadscraper.lead_scraper import seen_places

REGION = SimpleNamespace(country="DE", code="BY")


def test_unknown_place_is_not_seen():
	assert seen_places.is_seen("abc") is False
	assert seen_places.is_seen("") is False


def test_marked_place_is_seen_and_commits_immediately(fresh_db):
	seen_places.mark_seen("abc", result="Created", company_name="Polsterei A", lead_name="LEAD-1")
	assert seen_places.is_seen("abc") is True
	assert fresh_db.commits == 1


def test_marking_again_updates_instead_of_duplicating(fresh_db):
	seen_places.mark_seen("abc", result="Skipped", company_name="Polsterei A")
	seen_places.mark_seen("abc", result="Created", lead_name="LEAD-1")
	rows = fresh_db.store[seen_places.SEEN_PLACE]
	assert len(rows) == 1
	assert rows["abc"]["result"] == "Created"
	assert rows["abc"]["lead_name"] == "LEAD-1"


def test_errors_are_not_remembered():
	assert "error" not in seen_places.RESULT_MAP
	assert set(seen_places.RESULT_MAP) == {"created", "duplicate", "skipped"}


def test_state_key_ignores_case_and_matches_the_dialog_lookup():
	assert seen_places.state_key("Polsterei", REGION, "München") == seen_places.build_state_key(
		"polsterei", "DE", "BY", "münchen"
	)


def test_city_is_done_only_after_it_was_saved_as_done():
	assert seen_places.is_city_done("Polsterei", REGION, "München") is False
	seen_places.save_city_state("Polsterei", REGION, "München", done=False, places_total=20)
	assert seen_places.is_city_done("Polsterei", REGION, "München") is False
	seen_places.save_city_state("Polsterei", REGION, "München", done=True, places_total=20)
	assert seen_places.is_city_done("Polsterei", REGION, "München") is True


def test_other_query_or_city_is_not_done():
	seen_places.save_city_state("Polsterei", REGION, "München", done=True, places_total=20)
	assert seen_places.is_city_done("Sattlerei", REGION, "München") is False
	assert seen_places.is_city_done("Polsterei", REGION, "Augsburg") is False


def test_reopen_changes_only_done_rows_and_counts_them():
	seen_places.save_city_state("Polsterei", REGION, "München", done=True, places_total=20)
	seen_places.save_city_state("Polsterei", REGION, "Augsburg", done=False, places_total=5)
	names = [
		seen_places.state_key("Polsterei", REGION, "München"),
		seen_places.state_key("Polsterei", REGION, "Augsburg"),
	]
	assert seen_places.reopen_states(names) == 1
	assert seen_places.is_city_done("Polsterei", REGION, "München") is False


def test_reopening_keeps_the_seen_places():
	seen_places.mark_seen("abc", result="Created")
	seen_places.save_city_state("Polsterei", REGION, "München", done=True, places_total=1)
	seen_places.reopen_states([seen_places.state_key("Polsterei", REGION, "München")])
	assert seen_places.is_seen("abc") is True


def test_variant_has_its_own_state_and_plain_key_is_unchanged():
	plain = seen_places.state_key("Polsterei", REGION, "München")
	assert plain == "polsterei|de:by|münchen"
	assert seen_places.state_key("Polsterei", REGION, "München", "80331") == plain + "|80331"
	assert seen_places.state_key("Polsterei", REGION, "München", " ") == plain


def test_variant_state_is_tracked_separately(fresh_db):
	seen_places.save_city_state("Polsterei", REGION, "München", done=True, places_total=60)
	assert seen_places.is_city_done("Polsterei", REGION, "München", "80331") is False
	seen_places.save_city_state("Polsterei", REGION, "München", done=True, places_total=12, variant="80331")
	assert seen_places.is_city_done("Polsterei", REGION, "München", "80331") is True
	assert seen_places.is_city_done("Polsterei", REGION, "München", "80333") is False
	row = fresh_db.store[seen_places.SEARCH_STATE][
		seen_places.state_key("Polsterei", REGION, "München", "80331")
	]
	assert row["variant"] == "80331"


def test_known_place_closing_is_reported_once(fresh_db):
	seen_places.mark_seen("abc", result="Created", company_name="Polsterei A", lead_name="LEAD-1")
	assert seen_places.mark_known_closed("abc") == "LEAD-1"
	assert fresh_db.store[seen_places.SEEN_PLACE]["abc"]["result"] == "Closed"
	assert seen_places.mark_known_closed("abc") is None


def test_unknown_place_closing_is_ignored(fresh_db):
	assert seen_places.mark_known_closed("nope") is None
