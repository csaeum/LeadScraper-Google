"""Tracks progress of a Lead Scraper Run (search + import) in the
`Lead Scraper Run` doctype, so a user can see live status in the Frappe Desk
instead of only reading background-job logs.

All writes go through frappe.get_doc(...).save() rather than the lower-level
frappe.db.set_value() - a full save() triggers Frappe's own realtime
"doc_update" broadcast, so a Desk form left open on a running Lead Scraper Run
auto-refreshes as progress comes in.
"""

from __future__ import annotations

from typing import Any

import frappe


def create_run(
	query: str,
	regions: list[str],
	*,
	searchterm: str | None = None,
	limit_entries: int | None = None,
	job: str = "",
) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Lead Scraper Run",
			"query": query,
			"regions": ", ".join(regions),
			"searchterm": searchterm or "",
			"limit_entries": limit_entries,
			"job": job,
			"status": "Queued",
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return doc.name


def mark_started(run_name: str, *, cities_total: int) -> None:
	doc = frappe.get_doc("Lead Scraper Run", run_name)
	doc.status = "Running"
	doc.cities_total = cities_total
	doc.started_at = frappe.utils.now_datetime()
	doc.save(ignore_permissions=True)
	frappe.db.commit()


def update_progress(run_name: str, **fields: Any) -> None:
	doc = frappe.get_doc("Lead Scraper Run", run_name)
	for fieldname, value in fields.items():
		doc.set(fieldname, value)
	doc.save(ignore_permissions=True)
	frappe.db.commit()


def mark_finished(run_name: str, *, status: str, error_message: str = "") -> None:
	doc = frappe.get_doc("Lead Scraper Run", run_name)
	doc.status = status
	doc.finished_at = frappe.utils.now_datetime()
	if error_message:
		doc.error_message = error_message
	doc.save(ignore_permissions=True)
	frappe.db.commit()
