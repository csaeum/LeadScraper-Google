# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.

"""Test setup: a tiny in-memory stand-in for `frappe`, so the logic modules can be imported and
tested in CI without a bench, a site or a database. Only what the tested code actually calls."""

import sys
import types
from datetime import datetime

import pytest


class FakeDoc:
	def __init__(self, values, db):
		self.values = values
		self.db = db

	def insert(self, ignore_permissions=False):
		key = self.values.get("place_id") or self.values.get("state_key") or self.values.get("name")
		self.db.store.setdefault(self.values["doctype"], {})[key] = dict(self.values)
		return self


class FakeDB:
	def __init__(self):
		self.store = {}
		self.commits = 0

	def exists(self, doctype, name):
		return name in self.store.get(doctype, {})

	def get_value(self, doctype, name, fieldname):
		row = self.store.get(doctype, {}).get(name)
		return None if row is None else row.get(fieldname)

	def set_value(self, doctype, name, fieldname, value=None, update_modified=True):
		values = fieldname if isinstance(fieldname, dict) else {fieldname: value}
		self.store[doctype][name].update(values)

	def commit(self):
		self.commits += 1


def _build_fake_frappe():
	module = types.ModuleType("frappe")
	module.db = FakeDB()
	module.get_doc = lambda values: FakeDoc(values, module.db)
	module.utils = types.SimpleNamespace(now_datetime=datetime.now)
	return module


fake_frappe = _build_fake_frappe()
sys.modules["frappe"] = fake_frappe


@pytest.fixture(autouse=True)
def fresh_db():
	fake_frappe.db = FakeDB()
	return fake_frappe.db
