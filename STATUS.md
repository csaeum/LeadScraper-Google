# STATUS.md — LeadScraper-Google

> Portabler Übergabe-Mechanismus (siehe `~/AI-Rules-MD/base.md`). Beschreibt nur den
> aktuellen Moment, keine Geschichte — die steckt in Git-Commits, PR-Beschreibungen und
> Issue-Kommentaren.

## Aktueller Stand — 2026-11-27

**Aktives Issue:** keins. Alle Issues der vereinbarten Reihenfolge sind umgesetzt und gemergt: #19, #23,
#16, #18, #17 (Monatszähler, Kontingentschutz), #20 Stufe 1 (Suchaufträge), #29 (Suchvarianten je Stadt,
Feld `variants` am Auftrag, eigener Suchstand je Variante) und #30 (bekannte Orte, die Google als
`CLOSED_PERMANENTLY` meldet, werden in der Merkliste `Closed` und am Lead mit Notiz und Tag `Geschlossen`
markiert; ohne zusätzliche Anfragen, nur aus den Daten der Text-Suche). Aktueller Tag: `v2026-11-3`.
In `Docker-Stacks/frappe-crm-erp` sind Issue #8 (Healthcheck per `curl` auf ein statisches Asset) und das
CI-Setup (Forgejo-CI, GitHub-Release-Checks, Dependabot) gemergt; Dependabot alerts sind aktiv.

**Wo online:** Quellcode und Tags auf Forgejo (`git.web-seo-consulting.eu/Frappe-Projekte/LeadScraper-Google`) und im GitHub-Mirror
(`github.com/csaeum/LeadScraper-Google`, Tags bis `v2026-11-3`, kein GitHub-Release). Die App läuft nur in der Demo
(`http://crm.localdomain:8080`), eine Produktivumgebung gibt es noch nicht.

**Nächster Schritt:** Keiner vereinbart. Der Scheduler startet Suchaufträge täglich; ein echter
mehrtägiger Lauf (Auftrag über Nacht) wurde noch nicht beobachtet, getestet sind „Jetzt ausführen",
Tageslimit, Ziel/Waiting, Wiederholung und Varianten. `JOB-00008` wartet bis 2026-12-06 auf seine
Wiederholung. Im Stack-Repo wirkt der Healthcheck-Fix erst nach `docker compose up -d frontend`
(Container wird neu erstellt, Label `autoheal=true`).

**Tageslimit beim Testen:** `SearchTextRequest` und `GetPlaceRequest` sind in der Cloud Console auf 30
pro Tag begrenzt. Am 2026-11-19 nicht erreicht (ca. 13 von 30 genutzt), kein Test wartet.

**Blocker / Offene Fragen:**
- SKU-Einordnung (Text-Suche Pro, Details Enterprise) in der Cloud Console bestätigen (Abrechnung →
  Berichte, nach SKU), sobald Kosten-Daten da sind; Gratis-Kontingente 5.000/1.000 gegen die aktuelle
  Google-Preisliste prüfen.
- Testdaten in der Demo-Site (bleiben bewusst drin, Entscheidung 2026-11-22): Leads aus LSR-3 bis LSR-9 (München,
  Augsburg, Hamburg), Auftrag `JOB-00008` (Sattlerei Augsburg, Varianten Lechhausen/Haunstetten, Ziel 5, Tageslimit 5)
  und die dabei angelegten Leads.

**Streng beachten (prüft kein Test):**
- Gemergte, nicht mehr gebrauchte Branches immer löschen (lokal, Forgejo, GitHub), ohne Nachfrage; das
  GitHub-MCP kann keine Branches löschen, der Push-Mirror entfernt sie beim nächsten Sync.
- Gratis-Kontingent: nur **1.000 Abrufe pro Monat und Aufruf-Art** (Enterprise-Felder), nicht
  10.000. Ein Google-Budget warnt nur; hart begrenzen nur die Tageslimits in der Console.
- API-Schlüssel und Zugangsdaten nie in Dateien, Git oder Chat; der Schlüssel liegt nur in den
  Settings der Demo-Site und wird vom User selbst eingetragen.
- Datenbankmigrationen nur nach ausdrücklicher Bestätigung; Neuanfänge immer auf eigenem Branch.
- Nach jeder Python-Änderung `docker restart` von `backend`, `websocket`, `queue-short`,
  `queue-long`, `scheduler`, danach `frontend`.
- Eine Stadt mit Suchstand `Done` wird nie wieder durchsucht. Soll sie erneut laufen, den Eintrag in
  `Lead Scraper Search State` auf `Open` setzen (Button „Wieder öffnen", Listen-Massenaktion oder Hinweis im Suchdialog).
- Die Monatszählung ist lokal (nur Läufe dieser App, alte Läufe ohne Aufteilung nach Aufruf-Art);
  maßgeblich bleibt die Cloud Console. Das Tagesbudget der Suchaufträge rechnet brutto und greift nur
  mit gepflegten Preisen in den Settings.

**Stolperfallen (für den nächsten Agenten):**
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
- Zugangsdaten der Demo-Site (`crm.localdomain:8080`, Administrator) stehen bewusst nicht im Repo;
  bei Christian erfragen. Im Chrome war er zuletzt bereits angemeldet.
