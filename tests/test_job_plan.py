# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Tests for the search job planning rules (pure functions)."""

from datetime import date

from leadscraper.lead_scraper import job_plan
from leadscraper.lead_scraper.job_plan import plan_day

BASE = {
	"target": 100,
	"created_cycle": 0,
	"daily_limit": 10,
	"created_today": 0,
	"daily_budget": 0,
	"cost_today": 0,
}


def plan(**overrides):
	return plan_day(**{**BASE, **overrides})


def test_daily_limit_caps_the_run():
	assert plan().limit_entries == 10


def test_remaining_target_caps_below_the_daily_limit():
	assert plan(created_cycle=95).limit_entries == 5


def test_today_already_created_reduces_the_cap():
	assert plan(created_today=7).limit_entries == 3


def test_daily_limit_used_up_skips_the_run():
	result = plan(created_today=10)
	assert result.skip_reason
	assert result.limit_entries is None


def test_target_reached_skips_the_run():
	assert "Ziel" in plan(created_cycle=100).skip_reason


def test_zero_means_no_limit():
	result = plan(target=0, daily_limit=0, daily_budget=0)
	assert (result.limit_entries, result.max_cost, result.skip_reason) == (None, None, "")


def test_budget_left_becomes_the_cost_cap():
	assert plan(daily_budget=5, cost_today=1.5).max_cost == 3.5


def test_budget_used_up_skips_the_run():
	assert "Tagesbudget" in plan(daily_budget=5, cost_today=5).skip_reason


def test_cycle_outcomes():
	assert job_plan.evaluate_cycle(created_cycle=100, target=100, all_cities_done=False) == job_plan.COMPLETED
	assert job_plan.evaluate_cycle(created_cycle=30, target=100, all_cities_done=True) == job_plan.EXHAUSTED
	assert job_plan.evaluate_cycle(created_cycle=30, target=100, all_cities_done=False) == job_plan.CONTINUE
	assert job_plan.evaluate_cycle(created_cycle=500, target=0, all_cities_done=False) == job_plan.CONTINUE


def test_target_reached_wins_over_exhausted():
	assert job_plan.evaluate_cycle(created_cycle=100, target=100, all_cities_done=True) == job_plan.COMPLETED


def test_no_repeat_without_weeks():
	assert job_plan.next_repeat(date(2026, 11, 1), 0, date(2026, 11, 20)) is None


def test_repeat_after_the_interval():
	assert job_plan.next_repeat(date(2026, 11, 1), 4, date(2026, 11, 20)) == date(2026, 11, 29)


def test_overdue_repeat_starts_tomorrow_at_the_earliest():
	assert job_plan.next_repeat(date(2026, 9, 1), 2, date(2026, 11, 20)) == date(2026, 11, 21)
