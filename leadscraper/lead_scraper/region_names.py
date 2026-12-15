"""Region code -> display name lookup for DE/AT/CH.

Ported from the old wsc_py_leadscraper project's import_leads.py (pure data,
Mautic-independent) - dropped during the initial port to this app and needed
again for the CRM Territory hierarchy.
"""

from __future__ import annotations

REGION_NAMES: dict[str, dict[str, str]] = {
	"DE": {
		"BB": "Brandenburg",
		"BE": "Berlin",
		"BW": "Baden-Württemberg",
		"BY": "Bayern",
		"HB": "Bremen",
		"HE": "Hessen",
		"HH": "Hamburg",
		"MV": "Mecklenburg-Vorpommern",
		"NI": "Niedersachsen",
		"NRW": "Nordrhein-Westfalen",
		"RP": "Rheinland-Pfalz",
		"SH": "Schleswig-Holstein",
		"SL": "Saarland",
		"SN": "Sachsen",
		"ST": "Sachsen-Anhalt",
		"TH": "Thüringen",
	},
	"AT": {
		"BGL": "Burgenland",
		"KTN": "Kärnten",
		"NOE": "Niederösterreich",
		"OOE": "Oberösterreich",
		"SBG": "Salzburg",
		"STM": "Steiermark",
		"TIR": "Tirol",
		"VBG": "Vorarlberg",
		"W": "Wien",
	},
	"CH": {
		"AG": "Aargau",
		"AI": "Appenzell Innerrhoden",
		"AR": "Appenzell Ausserrhoden",
		"BE_CH": "Bern",
		"BL": "Basel-Landschaft",
		"BS": "Basel-Stadt",
		"FR": "Freiburg",
		"GE": "Genf",
		"GL": "Glarus",
		"GR": "Graubünden",
		"JU": "Jura",
		"LU": "Luzern",
		"NE": "Neuenburg",
		"NW": "Nidwalden",
		"OW": "Obwalden",
		"SG": "St. Gallen",
		"SH": "Schaffhausen",
		"SO": "Solothurn",
		"SZ": "Schwyz",
		"TG": "Thurgau",
		"TI": "Tessin",
		"UR": "Uri",
		"VD": "Waadt",
		"VS": "Wallis",
		"ZG": "Zug",
		"ZH": "Zürich",
	},
}


def region_name(country_code: str, region_code: str) -> str:
	"""Full region name, or the code itself if unknown (never fails)."""
	return REGION_NAMES.get(country_code, {}).get(region_code, region_code)
