# Stolperfallen – LeadScraper-Google

Dauerhafte technische Erkenntnisse aus der Entwicklung. Der laufende Stand steht in `STATUS.md`, die Struktur in `Projekt.md`.

- Der Stadt-Filter braucht den exakten Namen aus den Regionsdaten (oder `*`): Hamburg heißt
  „Hamburg, Freie und Hansestadt". Mit „Hamburg" findet ein Lauf bzw. `leadscraper-backfill-place-ids`
  keine Stadt (0 Requests).
- Konvertierter Lead hängt im Kreis aus `CRM Organization`, `Address` und Lead: erst
  `Organization.address` leeren, dann Adresse, Organisation, Notizen, zuletzt den Lead löschen.
  Merkliste und Suchstand verweisen nur per Textfeld auf Leads und blockieren das Löschen nicht.
- Nach einem Suchstart zeigt die Seite des `Lead Scraper Run` den Status erst nach Neuladen;
  der Stand in der Datenbank ist maßgeblich.
- Der Suchdialog im Browser (Desk, Lead Scraper Settings → „Leads suchen") braucht beim
  Automatisieren Wartezeit nach dem Öffnen und nach jeder Auswahl, sonst landen Eingaben im
  falschen Feld.
- Neue Felder eines Single-Doctypes bekommen auf bestehenden Sites ihren Standardwert nicht von selbst:
  dafür einen Patch in `patches.txt` anlegen (Beispiel `set_usage_defaults`).
- `frappe.get_all` erlaubt keine SQL-Funktionen als Text; Summen mit `{"SUM": "feld", "as": "name"}`.
- `bench execute` mit Modulpfad liefert manchmal `NameError`; mit `--kwargs` bzw. `run-patch` geht es.
- MariaDB (Safe-Update-Modus) lehnt `update` ohne Schlüssel in `WHERE` ab, z. B. `where name='...'` setzen.
- Google liefert pro Suchanfrage höchstens 60 Treffer, bei kleinen Städten deutlich weniger; große Städte
  über `variants` (PLZ/Stadtteile) am Auftrag abdecken, jede Variante kostet bis zu 3 Text-Suchen.
- Die Verbindung zu GitHub-Downloads kann langsam sein: Dann scheitert im Job `sicherheit` der
  Schritt „Werkzeuge installieren" per `curl: (28)` (Download stockt bei ca. 3,5 von 8,2 MB, drei
  Versuche à 3 Minuten). Laufende Läufe abbrechen (`cancel_workflow_run`) und per Forgejo-MCP
  `dispatch_workflow` (ref = Branch) neu starten, kein neuer Commit nötig; später klappt es meist
  (Lauf dauert dann ca. 1,5 Minuten). Ein Merge braucht einen grünen Lauf; `merge_pull_request`
  verlangt den Parameter `style`.
- `scripts/ci-local.sh` braucht `FORGEJO_RUNNER=<Pfad>`; das Binary (v13.2.0, `code.forgejo.org`)
  lag nur im Scratchpad und ist nach einem Neustart vermutlich weg.
- Der Dev-Mount der Demo-Stack-Umgebung zeigt auf den Arbeitsstand dieses Repos; vor Tests auf den
  gewünschten Branch wechseln. Der `ner-service` wird aus `main` auf Forgejo gebaut
  (`docker compose … build ner-service`). Site: `crm.localdomain`, Container `frappe-crm-erp-backend`.
