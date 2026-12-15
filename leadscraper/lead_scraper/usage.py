# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Pure helpers for the monthly Google Places usage display (no Frappe, easy to test).

The counts come from our own `Lead Scraper Run` documents, so they only cover runs
started through this app. The Google Cloud Console stays the authoritative source.
"""

from __future__ import annotations

from dataclasses import dataclass

OK = "ok"
WARN = "warn"
BLOCKED = "blocked"


@dataclass(frozen=True)
class UsageLine:
	kind: str
	label: str
	used: int
	free: int
	percent: int
	status: str
	estimated_cost: float


def evaluate(
	kind: str, label: str, used: int, free: int, warn_percent: int, price_per_1000: float
) -> UsageLine:
	"""Compares `used` requests with the free monthly allowance `free` (0 = no allowance known:
	nothing to compare against, so never warn or block). `estimated_cost` is the cost of the
	requests above the allowance."""
	percent = int(used * 100 / free) if free > 0 else 0
	if free > 0 and used >= free:
		status = BLOCKED
	elif free > 0 and percent >= warn_percent:
		status = WARN
	else:
		status = OK
	cost = round(max(used - max(free, 0), 0) * price_per_1000 / 1000, 4)
	return UsageLine(kind, label, used, free, percent, status, cost)


def overall_status(lines: list[UsageLine]) -> str:
	statuses = {line.status for line in lines}
	if BLOCKED in statuses:
		return BLOCKED
	if WARN in statuses:
		return WARN
	return OK


def describe(lines: list[UsageLine]) -> str:
	"""German one-line message for every line that is not OK (empty if all are fine)."""
	parts = []
	for line in lines:
		if line.status == BLOCKED:
			parts.append(
				f"{line.label}: Gratis-Kontingent erreicht ({line.used} von {line.free} Abrufen im Monat)"
			)
		elif line.status == WARN:
			parts.append(
				f"{line.label}: {line.percent} % des Gratis-Kontingents verbraucht ({line.used} von {line.free})"
			)
	return "; ".join(parts)
