# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Tests for the monthly usage evaluation (pure functions)."""

from leadscraper.lead_scraper.usage import BLOCKED, OK, WARN, describe, evaluate, overall_status


def test_below_threshold_is_ok():
	line = evaluate("details", "Place Details", 500, 1000, 80, 0)
	assert (line.status, line.percent) == (OK, 50)


def test_warns_at_threshold():
	assert evaluate("details", "Place Details", 800, 1000, 80, 0).status == WARN


def test_blocked_when_allowance_is_used_up():
	assert evaluate("details", "Place Details", 1000, 1000, 80, 0).status == BLOCKED
	assert evaluate("details", "Place Details", 1200, 1000, 80, 0).status == BLOCKED


def test_no_known_allowance_never_warns():
	line = evaluate("details", "Place Details", 5000, 0, 80, 0)
	assert (line.status, line.percent) == (OK, 0)


def test_cost_counts_only_requests_above_the_allowance():
	assert evaluate("details", "Place Details", 1500, 1000, 80, 20).estimated_cost == 10.0
	assert evaluate("details", "Place Details", 900, 1000, 80, 20).estimated_cost == 0.0


def test_overall_status_takes_the_worst_line():
	ok = evaluate("a", "A", 1, 1000, 80, 0)
	warn = evaluate("b", "B", 900, 1000, 80, 0)
	blocked = evaluate("c", "C", 1000, 1000, 80, 0)
	assert overall_status([ok]) == OK
	assert overall_status([ok, warn]) == WARN
	assert overall_status([ok, warn, blocked]) == BLOCKED


def test_describe_names_only_lines_that_are_not_ok():
	ok = evaluate("a", "Text-Suche", 1, 1000, 80, 0)
	blocked = evaluate("b", "Place Details", 1000, 1000, 80, 0)
	message = describe([ok, blocked])
	assert "Place Details" in message
	assert "Text-Suche" not in message
	assert describe([ok]) == ""
