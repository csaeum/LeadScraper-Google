"""Generic German NER mini-service (person names) used by LeadScraper-Google.

Runs isolated from the Frappe bench because spaCy's `thinc` dependency has no
wheel for the Python version the bench requires (see Projekt.md). Deliberately
free of Impressum-specific logic - that stays in website_scan.py so this
service remains a plain, reusable "text in, persons out" building block.
"""

from __future__ import annotations

import spacy
from flask import Flask, jsonify, request

nlp = spacy.load("de_core_news_sm")

app = Flask(__name__)


@app.get("/health")
def health() -> tuple[dict, int]:
	return {"status": "ok"}, 200


@app.post("/extract-persons")
def extract_persons() -> tuple[dict, int]:
	payload = request.get_json(silent=True) or {}
	text = payload.get("text", "")
	if not isinstance(text, str) or not text.strip():
		return jsonify({"persons": []}), 200

	doc = nlp(text)
	persons = [
		{"name": ent.text, "start": ent.start_char, "end": ent.end_char}
		for ent in doc.ents
		if ent.label_ == "PER"
	]
	return jsonify({"persons": persons}), 200


if __name__ == "__main__":
	from waitress import serve

	serve(app, host="0.0.0.0", port=8500)
