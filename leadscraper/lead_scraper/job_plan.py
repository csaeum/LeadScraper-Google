# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Pure planning rules for search jobs (no Frappe, so they run in CI tests).

A job works through one search over several days: each day it may create at most
`daily_limit` leads and spend at most `daily_budget` EUR (estimated), until the
`target` is reached or the search is exhausted. Optionally the job repeats every
`repeat_weeks` weeks.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

COMPLETED = "completed"
EXHAUSTED = "exhausted"
CONTINUE = "continue"


@dataclass
class DayPlan:
	limit_entries: int | None  # max leads to create in today's run (None = no cap)
	max_cost: float | None  # max estimated cost in EUR for today's run (None = no cap)
	skip_reason: str = ""  # set when nothing may run today


def plan_day(
	*,
	target: int,
	created_cycle: int,
	daily_limit: int,
	created_today: int,
	daily_budget: float,
	cost_today: float,
) -> DayPlan:
	"""Works out what a run may do today. 0 means "no limit" for target, daily limit and budget."""
	caps: list[int] = []
	if target > 0:
		left = target - created_cycle
		if left <= 0:
			return DayPlan(None, None, "Ziel bereits erreicht.")
		caps.append(left)
	if daily_limit > 0:
		left_today = daily_limit - created_today
		if left_today <= 0:
			return DayPlan(None, None, "Tageslimit für heute erreicht, weiter am nächsten Tag.")
		caps.append(left_today)

	max_cost: float | None = None
	if daily_budget > 0:
		budget_left = daily_budget - cost_today
		if budget_left <= 0:
			return DayPlan(None, None, "Tagesbudget für heute erreicht, weiter am nächsten Tag.")
		max_cost = round(budget_left, 4)

	return DayPlan(min(caps) if caps else None, max_cost)


def evaluate_cycle(*, created_cycle: int, target: int, all_cities_done: bool) -> str:
	"""What happens to the job after a run: target reached, search exhausted, or carry on."""
	if target > 0 and created_cycle >= target:
		return COMPLETED
	if all_cities_done:
		return EXHAUSTED
	return CONTINUE


def next_repeat(cycle_started: date, repeat_weeks: int, today: date) -> date | None:
	"""Day the next cycle may start, or None if the job does not repeat. Never earlier than
	tomorrow, so a cycle that took longer than the interval cannot loop within one day."""
	if repeat_weeks <= 0:
		return None
	return max(cycle_started + timedelta(weeks=repeat_weeks), today + timedelta(days=1))
