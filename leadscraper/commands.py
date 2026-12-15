"""bench leadscraper-search|leadscraper-import|leadscraper-run - CLI entry points.

bench registers all app commands in one flat namespace (there is no
"bench <app> <command>" grouping), so these are prefixed to avoid colliding
with other apps' commands. Discovered via `leadscraper.commands` - bench
imports that module name directly, independent of any hooks.py entry.

Two workflows are supported:

- One-shot: `bench leadscraper-run --query ... --regions ...`
- Two-phase (search, review, then import): `bench leadscraper-search --query
  ... --regions ... --output leads.json`, inspect the file, then
  `bench leadscraper-import --input leads.json --query ...`
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import click
import frappe
from frappe.commands import get_site, pass_context


def _connect(context) -> None:
	frappe.init(get_site(context))
	frappe.connect()


def _default_output_path(query: str) -> Path:
	safe_query = "".join(char.lower() if char.isalnum() else "_" for char in query).strip("_")
	timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
	return Path(f"{safe_query or 'leads'}_{timestamp}.json")


@click.command("leadscraper-search")
@click.option("--query", required=True, help="Suchbegriff, z.B. Polsterei")
@click.option("--regions", required=True, multiple=True, help="Regionen/Laender, z.B. BY NRW AT CH")
@click.option("--limit-cities", type=int, default=None, help="Max. Staedte pro Region")
@click.option("--searchterm", default=None, help="Wildcard-Filter fuer Staedtenamen, z.B. 'K*'")
@click.option(
	"--output",
	type=click.Path(),
	default=None,
	help="JSON-Ausgabedatei (Default: <query>_<zeitstempel>.json)",
)
@click.option(
	"--dry-run",
	is_flag=True,
	default=False,
	help="Nur geplante Staedte-Suchen anzeigen, ohne Google aufzurufen",
)
@pass_context
def search(context, query, regions, limit_cities, searchterm, output, dry_run):
	"""Sucht Leads via Google Places, ohne sie zu importieren."""
	from leadscraper.lead_scraper.google_places import SearchError, plan_city_searches, search_leads

	_connect(context)
	try:
		if dry_run:
			plan = plan_city_searches(list(regions), limit_cities=limit_cities, searchterm=searchterm)
			click.echo(f"{len(plan)} geplante Staedte-Suchen:")
			for region, city in plan[:20]:
				click.echo(f"  {region.country}:{region.code} {city} -> {query} {city} {region.name}")
			if len(plan) > 20:
				click.echo(f"  ... {len(plan) - 20} weitere")
			return

		rows = search_leads(query, list(regions), limit_cities=limit_cities, searchterm=searchterm)
		output_path = Path(output) if output else _default_output_path(query)
		output_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
		click.echo(f"{len(rows)} Leads gefunden, geschrieben nach {output_path}")
	except SearchError as exc:
		raise click.ClickException(str(exc)) from exc
	finally:
		frappe.destroy()


@click.command("leadscraper-import")
@click.option(
	"--input", "input_path", required=True, type=click.Path(exists=True), help="JSON-Datei aus 'search'"
)
@click.option("--query", required=True, help="Suchbegriff (fuer Tag-Zuweisung)")
@click.option("--timeout", type=float, default=12.0, help="Website-Timeout in Sekunden")
@click.option("--source", default="Google Business", help="CRM Lead Source")
@click.option("--limit", type=int, default=None, help="Nur die ersten N Zeilen verarbeiten (zum Testen)")
@pass_context
def import_leads(context, input_path, query, timeout, source, limit):
	"""Importiert Leads aus einer JSON-Datei (von 'search' erzeugt) in CRM Lead."""
	from leadscraper.lead_scraper.tasks import import_rows

	_connect(context)
	try:
		rows = json.loads(Path(input_path).read_text(encoding="utf-8"))
		if limit is not None:
			rows = rows[:limit]

		def on_progress(index, total, row):
			click.echo(f"[{index}/{total}] {row.get('name', '')}")

		summary = import_rows(
			rows, query=query, timeout=timeout, source_name=source, progress_callback=on_progress
		)
		_echo_summary(summary)
	finally:
		frappe.destroy()


@click.command("leadscraper-run")
@click.option("--query", required=True, help="Suchbegriff, z.B. Polsterei")
@click.option("--regions", required=True, multiple=True, help="Regionen/Laender, z.B. BY NRW AT CH")
@click.option("--limit-cities", type=int, default=None, help="Max. Staedte pro Region")
@click.option("--searchterm", default=None, help="Wildcard-Filter fuer Staedtenamen, z.B. 'K*'")
@click.option("--timeout", type=float, default=12.0, help="Website-Timeout in Sekunden")
@click.option("--source", default="Google Business", help="CRM Lead Source")
@pass_context
def run(context, query, regions, limit_cities, searchterm, timeout, source):
	"""Sucht Leads via Google Places und importiert sie in einem Rutsch in CRM Lead."""
	from leadscraper.lead_scraper.google_places import SearchError
	from leadscraper.lead_scraper.tasks import run as run_task

	_connect(context)
	try:

		def on_progress(index, total, row):
			click.echo(f"[{index}/{total}] {row.get('name', '')}")

		summary = run_task(
			query,
			list(regions),
			limit_cities=limit_cities,
			searchterm=searchterm,
			timeout=timeout,
			source_name=source,
			progress_callback=on_progress,
		)
		_echo_summary(summary)
	except SearchError as exc:
		raise click.ClickException(str(exc)) from exc
	finally:
		frappe.destroy()


@click.command("leadscraper-backfill-place-ids")
@click.option("--query", required=True, help="Suchbegriff des frueheren Laufs, z.B. Polsterei")
@click.option("--regions", required=True, multiple=True, help="Regionen/Laender, z.B. HH")
@click.option("--searchterm", default=None, help="Stadt-Filter des frueheren Laufs, z.B. Hamburg")
@pass_context
def backfill_place_ids(context, query, regions, searchterm):
	"""Traegt place_ids fuer Leads nach, die vor der Merkliste importiert wurden.

	Macht nur die Text-Suche (keine Place-Details-Abrufe) und ordnet die Treffer
	den Leads per Firmenname zu."""
	from leadscraper.lead_scraper.google_places import SearchError
	from leadscraper.lead_scraper.seen_places import backfill_place_ids as backfill

	_connect(context)
	try:
		summary = backfill(query, list(regions), searchterm=searchterm)
		click.echo(f"{summary['matched']} Leads zugeordnet ({summary['requests']} Google-Requests)")
	except SearchError as exc:
		raise click.ClickException(str(exc)) from exc
	finally:
		frappe.destroy()


def _echo_summary(summary: dict) -> None:
	click.echo(
		f"Fertig: {summary['created']} angelegt, {summary['duplicate']} Duplikate, "
		f"{summary['skipped']} uebersprungen, {summary['error']} Fehler (von {summary['total']})"
	)


commands = [search, import_leads, run, backfill_place_ids]
