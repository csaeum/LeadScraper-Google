# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Gives the monthly-usage settings their defaults on sites whose Settings doc predates them
(Frappe does not back-fill defaults of new fields into an existing Single doctype)."""

import frappe

DEFAULTS = {
	"monthly_free_text_search": 5000,
	"monthly_free_details": 1000,
	"usage_warn_percent": 80,
	"block_at_limit": 1,
}


def execute() -> None:
	# get_single_value would return the 0 default for a missing row, so look at the stored rows.
	stored = {
		row[0]
		for row in frappe.db.sql("select field from tabSingles where doctype = %s", "Lead Scraper Settings")
	}
	for fieldname, value in DEFAULTS.items():
		if fieldname not in stored:
			frappe.db.set_single_value("Lead Scraper Settings", fieldname, value)
