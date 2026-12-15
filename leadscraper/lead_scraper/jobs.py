# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Search jobs: a stored search that is worked through day by day.

The daily scheduler calls `run_due_jobs`; each active job gets one `Lead Scraper Run`
capped by the job's daily limit, remaining target and remaining daily budget (see
job_plan.py). After the run the job decides whether it carries on tomorrow, is completed
(target reached), is exhausted (no new places left) or waits for its next repetition.
"""

from __future__ import annotations

from typing import Any

import frappe

from leadscraper.lead_scraper import job_plan, run_tracking, seen_places, tasks
from leadscraper.lead_scraper.google_places import plan_city_searches, search_variants

JOB = "Lead Scraper Job"
RUN = "Lead Scraper Run"
RUNNABLE = ("Active", "Waiting")


def split_regions(regions: str) -> list[str]:
	return [region.strip() for region in regions.split(",") if region.strip()]


def job_cities(doc: Any) -> list[tuple[Any, str]]:
	return plan_city_searches(split_regions(doc.regions), searchterm=doc.searchterm or None)


def job_variants(doc: Any) -> list[str]:
	"""Extra search terms of the job, one per line (without the plain city search)."""
	return search_variants((doc.variants or "").splitlines())[1:]


def job_state_keys(doc: Any) -> list[str]:
	return [
		seen_places.state_key(doc.query, region, city, variant)
		for region, city in job_cities(doc)
		for variant in search_variants(job_variants(doc))
	]


def run_due_jobs() -> None:
	"""Scheduler entry point (daily): queues every enabled job that is still running or waiting."""
	for name in frappe.get_all(JOB, filters={"enabled": 1, "status": ["in", list(RUNNABLE)]}, pluck="name"):
		enqueue_job(name)


def enqueue_job(name: str) -> None:
	frappe.enqueue(
		"leadscraper.lead_scraper.jobs.run_job",
		queue="long",
		timeout=6 * 60 * 60,
		job_id=f"leadscraper-job-{name}",
		deduplicate=True,
		job=name,
	)


def usage_today(job: str) -> tuple[int, float]:
	"""Leads created and estimated cost of today's runs of this job."""
	today = frappe.utils.getdate(frappe.utils.nowdate())
	total = frappe.get_all(
		RUN,
		filters={"job": job, "started_at": [">=", today]},
		fields=[
			{"SUM": "leads_created", "as": "created"},
			{"SUM": "estimated_cost", "as": "cost"},
		],
	)[0]
	return frappe.utils.cint(total.get("created")), frappe.utils.flt(total.get("cost"))


def start_new_cycle(doc: Any) -> int:
	"""Opens the job's cities again and resets the cycle counter. Known places stay in the
	memory, so the repeated search only pays for the text search and for new places."""
	reopened = seen_places.reopen_states(job_state_keys(doc))
	doc.status = "Active"
	doc.leads_created_cycle = 0
	doc.cycle_started_at = frappe.utils.nowdate()
	doc.next_repeat_at = None
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return reopened


def run_job(job: str) -> dict[str, Any]:
	"""Runs one day's work of a job. Returns a small result dict (also useful for tests)."""
	doc = frappe.get_doc(JOB, job)
	if not doc.enabled or doc.status not in RUNNABLE:
		return {"started": False, "reason": "inactive"}

	today = frappe.utils.getdate(frappe.utils.nowdate())
	if doc.status == "Waiting":
		if doc.next_repeat_at and today < frappe.utils.getdate(doc.next_repeat_at):
			return {"started": False, "reason": "waiting"}
		start_new_cycle(doc)
	if not doc.cycle_started_at:
		doc.cycle_started_at = today

	# Target reached already (e.g. lowered afterwards): close the cycle instead of idling forever.
	if (doc.target_leads or 0) > 0 and (doc.leads_created_cycle or 0) >= doc.target_leads:
		close_cycle(doc, job_plan.COMPLETED)
		doc.save(ignore_permissions=True)
		frappe.db.commit()
		return {"started": False, "reason": doc.last_message}

	created_today, cost_today = usage_today(job)
	plan = job_plan.plan_day(
		target=doc.target_leads or 0,
		created_cycle=doc.leads_created_cycle or 0,
		daily_limit=doc.daily_limit or 0,
		created_today=created_today,
		daily_budget=doc.daily_budget or 0,
		cost_today=cost_today,
	)
	if plan.skip_reason:
		doc.last_message = plan.skip_reason
		doc.save(ignore_permissions=True)
		frappe.db.commit()
		return {"started": False, "reason": plan.skip_reason}

	regions = split_regions(doc.regions)
	run_name = run_tracking.create_run(
		doc.query,
		regions,
		searchterm=doc.searchterm or None,
		limit_entries=plan.limit_entries,
		job=job,
	)
	error = ""
	try:
		tasks.run(
			doc.query,
			regions,
			searchterm=doc.searchterm or None,
			limit_entries=plan.limit_entries,
			run_name=run_name,
			max_cost=plan.max_cost,
			variants=job_variants(doc),
		)
	except Exception as exc:
		# tasks.run already marked the run as Failed; the job stays active and retries tomorrow.
		error = str(exc)
		frappe.log_error(title="LeadScraper: job run failed", message=frappe.get_traceback())

	finish_job(job, run_name, plan, error)
	return {"started": True, "run": run_name, "error": error}


def finish_job(job: str, run_name: str, plan: job_plan.DayPlan, error: str) -> None:
	doc = frappe.get_doc(JOB, job)
	created, cost = frappe.db.get_value(RUN, run_name, ["leads_created", "estimated_cost"]) or (0, 0)
	created = frappe.utils.cint(created)
	doc.leads_created_cycle = (doc.leads_created_cycle or 0) + created
	doc.leads_created_total = (doc.leads_created_total or 0) + created
	doc.last_run = run_name
	doc.last_run_at = frappe.utils.now_datetime()

	if error:
		doc.last_message = f"Lauf fehlgeschlagen, neuer Versuch beim nächsten Durchlauf: {error}"
	else:
		all_done = all(
			frappe.db.get_value(seen_places.SEARCH_STATE, key, "status") == "Done"
			for key in job_state_keys(doc)
		)
		outcome = job_plan.evaluate_cycle(
			created_cycle=doc.leads_created_cycle,
			target=doc.target_leads or 0,
			all_cities_done=all_done,
		)
		if outcome == job_plan.CONTINUE:
			doc.status = "Active"
			if plan.max_cost and frappe.utils.flt(cost) >= plan.max_cost:
				doc.last_message = "Tagesbudget erreicht, weiter am nächsten Tag."
			elif plan.limit_entries and created >= plan.limit_entries:
				doc.last_message = "Tageslimit erreicht, weiter am nächsten Tag."
			else:
				doc.last_message = "Lauf beendet, weiter am nächsten Tag."
		else:
			close_cycle(doc, outcome)

	doc.save(ignore_permissions=True)
	frappe.db.commit()


def close_cycle(doc: Any, outcome: str) -> None:
	"""Final state of a cycle (does not save): done for good, or waiting for its repetition."""
	finished = "Completed" if outcome == job_plan.COMPLETED else "Exhausted"
	reason = "Ziel erreicht" if finished == "Completed" else "Keine neuen Orte mehr"
	repeat_on = job_plan.next_repeat(
		frappe.utils.getdate(doc.cycle_started_at),
		doc.repeat_weeks or 0,
		frappe.utils.getdate(frappe.utils.nowdate()),
	)
	if repeat_on:
		doc.status = "Waiting"
		doc.next_repeat_at = repeat_on
		doc.last_message = f"{reason}, nächste Wiederholung ab {repeat_on}."
	else:
		doc.status = finished
		doc.last_message = f"{reason}."
