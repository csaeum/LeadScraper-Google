<!-- docs/install.md - LeadScraper-Google - START -->
# Installation & Betrieb — LeadScraper (Frappe Custom App)

Vollständige Anleitung: was wo liegt, wie man installiert (produktiv wie lokal), wie man
konfiguriert und die App benutzt.

---

## 1. Voraussetzungen

- Laufender Stack `Docker-Stacks/frappe-crm-erp` (Frappe + ERPNext + CRM) — siehe dortiges
  `README.md` / `docs/install.md`. LeadScraper installiert sich **in dessen Bench**, nicht
  eigenständig.
- Ein Google Places API Key (Google Cloud Console → „Places API (New)" aktivieren).

---

## 2. Was wo liegt — Code, Daten, Secrets

Das ist der häufigste Stolperstein bei Frappe-Apps: Code, Konfiguration und Daten liegen an
**drei unterschiedlichen Orten**, keiner davon ist „im App-Ordner" im klassischen Sinn.

| Was | Wo | Persistenz-Mechanismus |
|---|---|---|
| **App-Code** (Python: `google_places.py`, `website_scan.py`, `crm_lead_sync.py`, `tasks.py`, `commands.py`, DocType-Definitionen, `regions/`-Daten) | Dieses Git-Repo (`LeadScraper-Google`) | Git — Quelle der Wahrheit. Wird über `apps.json` in `frappe-crm-erp` ins Docker-Image gebaut (produktiv) oder per Bind-Mount live eingebunden (lokale Entwicklung, siehe Abschnitt 4). **Liegt selbst nirgends in einem Docker-Volume.** |
| **Custom Fields / DocType-Schema** (`custom_google_maps_url` etc. auf `CRM Lead`, `Lead Scraper Settings`-Doctype) | Als Fixture in diesem Repo (`leadscraper/fixtures/custom_field.json`, `leadscraper/lead_scraper/doctype/`) | Wird bei `bench install-app`/`bench migrate` in die Site-Datenbank geschrieben. Das **Ergebnis** (die tatsächlichen DB-Spalten/Doctype-Records) liegt danach im `sites`-Volume von `frappe-crm-erp`, nicht mehr hier. |
| **Google API Key + Such-Defaults** (`Lead Scraper Settings`) | Ausschließlich in der Site-Datenbank (`sites`-Volume von `frappe-crm-erp`), API-Key **verschlüsselt** (Fernet, gleicher Mechanismus wie Frappes Passwort-Felder allgemein) | **Nirgends in diesem Repo, nirgends in einer `.env`-Datei.** Wird einmalig im Frappe-Desk unter „Lead Scraper Settings" eingetragen — pro Site/Environment separat (kein Secret-Sharing über Git). |
| **Angelegte Leads, Tags, Notizen** (`CRM Lead`, `FCRM Note`, `Tag Link`) | Site-Datenbank, `sites`-Volume von `frappe-crm-erp` | Ganz normale Frappe-CRM-Daten, wie jeder andere über die UI angelegte Lead auch. |
| **`regions/`-JSON-Dateien** (DE/AT/CH Städte-Listen) | Dieses Repo, `leadscraper/lead_scraper/regions/` | Statische Referenzdaten, Teil des App-Codes — kein Laufzeit-Zustand, wird nicht vom Nutzer editiert. |
| **NER-Mini-Dienst** (`ner-service/`, spaCy-basierte Inhaber-Erkennung, siehe Abschnitt 7a) | Dieses Repo, eigener Ordner `ner-service/` (Dockerfile, `app.py`) | Eigener Container in `frappe-crm-erp/docker-compose.yml`, per Remote-Git-Build-Context gebaut — kein Bind-Mount/Dev-Overlay in der ersten Umsetzung. |

**Kurz:** Ändert sich der Code → hier committen + pushen. Ändert sich eine Einstellung/ein
API-Key → im Frappe-Desk der laufenden Instanz. Ändern sich Daten (Leads) → passiert automatisch
beim Scraping, liegt im `sites`-Volume von `frappe-crm-erp`.

---

## 3. Installation, Weg A — produktiv/reproduzierbar (empfohlen für Live-Server)

1. In `frappe-crm-erp/apps.json` sicherstellen, dass ein Eintrag für dieses Repo existiert:
   ```json
   { "url": "http://forgejo.localdomain/Frappe-Projekte/LeadScraper-Google.git", "branch": "main" }
   ```
   (Live-Server: ggf. eine andere erreichbare Git-URL/einen Zugriffs-Token verwenden, falls
   der Forgejo dort nicht öffentlich per HTTP-Git erreichbar ist — siehe Hinweis in
   `frappe-crm-erp/README.md` Abschnitt 2.)
2. Im `frappe-crm-erp`-Verzeichnis: `./build.sh` (baut das Image neu, `CACHE_BUST` sorgt
   automatisch dafür, dass wirklich neu geklont wird — ca. 20–40 Minuten).
3. Stack neu starten: `docker compose up -d --force-recreate backend websocket queue-short
   queue-long scheduler migrator frontend` (immer **alle** zusammen, siehe Troubleshooting
   Abschnitt 6 — sonst `502` durch veraltete DNS-Auflösung von `frontend`).
4. App auf der Site installieren (einmalig, danach über `migrate` idempotent):
   ```bash
   docker compose exec backend bench --site crm.localdomain install-app leadscraper
   ```

Dieser Weg baut die App fest ins Docker-Image ein (`apps/leadscraper` liegt danach im
Image-Layer) — reproduzierbar, kein manuelles Kopieren nötig.

---

## 4. Installation, Weg B — lokale Entwicklung ohne Rebuild

Für aktives Weiterentwickeln dieser App ist ein 20–40-minütiger Rebuild pro Codeänderung
unpraktikabel. `frappe-crm-erp` bringt dafür ein optionales Compose-Overlay mit, das den
lokalen Checkout dieses Repos direkt in die laufenden Container mountet (vollständige
Startbefehle-Referenz für alle Szenarien — lokal/Dev-Mount/Live — in
`frappe-crm-erp/README.md` bzw. `docs/install.md`, Abschnitt 3):

```bash
cd ../../Docker-Stacks/frappe-crm-erp
docker compose -f docker-compose.yml -f docker-compose.override.yml -f docker-compose.dev-apps.yml up -d
```

> **Wichtig:** `docker-compose.override.yml` muss hier **explizit** mit angegeben werden —
> es wird nur automatisch geladen, wenn `docker compose up` ganz ohne `-f` läuft. Fehlt es,
> startet der Stack zwar fehlerfrei, aber ohne den lokalen Port-Zugriff (Port 8080 dann nicht
> erreichbar).

Voraussetzung: Beide Repos liegen wie vorgesehen als Geschwisterverzeichnisse unter
`~/Entwicklungsumgebung/Forgejo/` (`Docker-Stacks/frappe-crm-erp` und
`Frappe-Projekte/LeadScraper-Google`) — der Pfad ist in `frappe-crm-erp/.env` über
`LEADSCRAPER_SRC_PATH` konfigurierbar, falls abweichend. Gemountet wird der **Repo-Root**
dieses Projekts (nicht nur der innere `leadscraper/`-Ordner) — bench/pip erwarten unter
`apps/leadscraper` dieselbe Struktur wie ein echtes `git clone` dorthin erzeugen würde
(`apps/leadscraper/pyproject.toml`, `apps/leadscraper/leadscraper/` als eigentliches
Python-Paket usw.).

Codeänderungen hier auf dem Host sind danach **sofort** im Container sichtbar (kein Rebuild,
ggf. reicht ein Neustart des betroffenen Service, z. B. `docker compose restart backend
frontend` nach Python-Änderungen).

**Wichtig:** Dieses Overlay ändert nur die laufenden Container, nicht das Image. Vor jedem
Push den echten Weg A (Rebuild) gegentesten — der bind-gemountete Stand kann sonst vom
tatsächlich gebauten Image abweichen. Details/Grenzen: `frappe-crm-erp/README.md`, Abschnitt 7.

Erstinstallation der App läuft identisch zu Weg A, Schritt 4 (`bench install-app leadscraper`).

---

## 5. Konfiguration

> Wie man einen Google Places API Key erstellt (Google Cloud Console, Billing, Einschränkungen,
> Kostenkontrolle): siehe [`docs/Config-Google-API.md`](Config-Google-API.md).

Im Frappe-Desk (nach Login): **Lead Scraper Settings** aufrufen (Suche im Desk oder direkt
`/app/lead-scraper-settings`).

| Feld | Beschreibung |
|---|---|
| Google API Key | Places API (New) Key aus der Google Cloud Console. Wird verschlüsselt gespeichert. |
| Sprache | Sprachcode für die Google-Places-Suche, Default `de` |
| Max. Ergebnisse pro Stadt | Default `100` (Google-API-Limit pro Suche) |
| Verzögerung zwischen Requests | Sekunden, Default `0.5` — Rate-Limiting-Puffer |
| Gratis-Kontingent Text-Suche / Place Details (pro Monat) | Standard 5.000 / 1.000, laut Google-Preisliste je SKU; gegen die aktuelle Liste prüfen (siehe Abschnitt 7c). |
| Warnschwelle (%) | Standard 80. Ab diesem Anteil des Gratis-Kontingents fragt der Suchdialog vor dem Start nach. |
| Lauf bei erreichtem Kontingent sperren | Standard an. Ist das Gratis-Kontingent einer Aufruf-Art verbraucht, startet kein neuer Lauf. |
| Preis Text-Suche / Place Details je 1.000 Abrufe (EUR) | Eigener Schätzwert aus der Google-Preisliste, Default `0` (dann zeigt die Kostenschätzung 0 EUR). Keine Live-Google-Cloud-Abrechnung — die ist ohnehin nie live (Stunden Verzögerung) und würde zusätzliche, breitere Google-Cloud-Berechtigungen brauchen. |

Diese Werte gelten pro Site/Environment und müssen bei einer neuen Installation (neuer
Live-Server, neue Test-Site) jedes Mal neu eingetragen werden — sie sind bewusst nicht Teil
dieses Repos.

---

## 6. CLI-Referenz

Alle Befehle laufen mit `bench --site <sitename> <befehl>`, z. B. `bench --site crm.localdomain
leadscraper-run ...`. `bench` gruppiert App-Befehle nicht (`bench leadscraper ...` gibt es
**nicht** — daher die Präfixierung `leadscraper-*`, siehe auch Issue-Historie).

### `leadscraper-search` — nur suchen, kein Import
```bash
bench --site crm.localdomain leadscraper-search \
  --query "Polsterei" --regions BY NRW \
  [--limit-cities 5] [--searchterm "K*"] \
  [--output leads.json] [--dry-run]
```
- `--regions`: Ländercode (`DE`/`AT`/`CH`, lädt alle Regionen), Region-Code (`BY`, `NRW`, `ZH`,
  `BE_CH`, ...) oder qualifiziert (`DE:SH` vs. `CH:SH` bei Namensüberschneidung).
- `--dry-run`: zeigt nur die geplanten Stadt-Suchen, ruft Google nicht auf.
- Ohne `--dry-run`: schreibt Ergebnisse als JSON nach `--output` (Default:
  `<query>_<zeitstempel>.json`).

### `leadscraper-import` — aus JSON-Datei in CRM Lead importieren
```bash
bench --site crm.localdomain leadscraper-import \
  --input /absoluter/pfad/leads.json --query "Polsterei" \
  [--timeout 12] [--source "Google Business"] [--limit 10]
```
**Wichtig:** `--input` braucht einen **absoluten Pfad** — `bench` wechselt intern ins
Site-Verzeichnis, bevor der Befehl läuft, relative Pfade zeigen dann ins Leere.

### `leadscraper-run` — Suche + Import in einem Rutsch
```bash
bench --site crm.localdomain leadscraper-run \
  --query "Polsterei" --regions BY \
  [--limit-cities 5] [--searchterm "K*"] [--timeout 12] [--source "Google Business"]
```

---

## 7. Was beim Import passiert (Kurzfassung — Details in `Projekt.md` / Issue #1)

1. Bereits vorhanden (E-Mail oder Firmenname)? → Notiz „Erneut gefunden am TT.MM.JJJJ"
   (`FCRM Note`) anhängen, kein Feld-Update.
2. Website vorhanden und erreichbar? → Impressum scannen, Lead anlegen.
3. Website vorhanden, aber tot? → Überspringen.
4. Keine Website, aber E-Mail bekannt? → Ohne Website anlegen.
5. Weder Website noch E-Mail? → Überspringen.

Feld-Mapping, Tag-Vergabe, `CRM Lead Source`-Autoanlage: siehe `leadscraper/lead_scraper/crm_lead_sync.py`.

`first_name` ist auf `CRM Lead` pflicht — wird aus dem gescannten Impressum-Inhaber befüllt,
sonst fällt es auf den Firmennamen zurück (garantiert, dass fehlende öffentliche Daten die
Lead-Anlage nie blockieren).

---

## 7a. Inhaber-Erkennung: NER-Mini-Dienst (spaCy)

Die im Impressum-Scan erkannten Inhaber-/Geschäftsführer-Namen (`extract_owner()` in
`website_scan.py`) kommen primär aus einer Regex; ein eigenständiger NER-Mini-Dienst
(`ner-service/`, spaCy-Modell `de_core_news_sm`) wird nur als gefilterte Zweitmeinung
hinzugezogen, wenn die Regex nichts findet.

**Warum ein eigener Container:** spaCys Kernabhängigkeit `thinc` hat kein PyPI-Wheel für die
Python-Version, die Frappes `develop`-Branch verlangt (`>=3.14,<3.15`). spaCy liefe in der
Bench selbst nur über einen riskanten Source-Build. Der Dienst läuft deshalb komplett isoliert
in einem eigenen Container mit Python 3.13 (`ner-service/Dockerfile`) — gefährdet die Frappe-
Bench nicht, unabhängig davon aktualisierbar.

**Warum Regex zuerst, nicht NER zuerst:** Ein Vergleichstest gegen 19 echte, bereits
importierte Leads zeigte, dass `extract_owner_regex()` strukturell strenger ist (verlangt
direkt nach dem Rollen-Keyword einen Großbuchstaben) und dadurch **nie** Unsinn liefert, nur
leer oder korrekt. spaCys kleines Modell (`de_core_news_sm`) markiert dagegen auf dichtem
DSGVO-/Cookie-Fließtext auch gewöhnliche großgeschriebene deutsche Substantive fälschlich als
PERSON (z. B. „Cookies", „Person", „Behörde", „Erstellers" — real beobachtet auf einer
Kundenseite). Kombiniert mit einer zu locker gewählten Keyword-Suche (jedes bloße Vorkommen
von „Inhaber" im Text, auch in der überall vorkommenden DSGVO-Floskel „...der Inhaber der
angegebenen E-Mail-Adresse...") konnte das zu handfesten Fehltreffern führen, die unbemerkt
als Personenname im CRM gelandet wären.

**Ablauf:** `website_scan.py::extract_owner()` versucht zuerst `extract_owner_regex()`. Nur
wenn die leer bleibt, wird `extract_owner_via_ner()` aufgerufen (HTTP
`POST http://ner-service:8500/extract-persons`, 3 Sekunden Timeout). Deren Auswahllogik nutzt
denselben strukturellen Anker wie die Regex (`OWNER_ROLE_ANCHOR_RE` — Keyword muss direkt von
einem Großbuchstaben gefolgt sein) und verwirft zusätzlich Kandidaten, die auf einer
Sperrliste bekannter Nicht-Namen-Wörter stehen (`OWNER_NER_BLOCKLIST` — GDPR-/Cookie-Jargon
sowie einzelne bekannte Namen aus verbreiteten Datenschutz-Textbausteinen, z. B. „Christian
Solmecke", ein Rechtsanwalt, dessen Name in vielen Kleinunternehmer-Vorlagen als Autor
auftaucht, aber nie der Seiteninhaber ist). Ist der Dienst nicht erreichbar oder liefert er
nach diesem Filter nichts, bleibt der Owner leer — gleiches Defense-in-Depth-Muster wie bei
`extract_email()`. Kein Nutzer-Setting nötig, die Dienst-URL ist eine feste Konstante
(Docker-Compose-Servicename).

**Bekannte Grenze:** Beide Verfahren suchen den Namen nur **nach** dem Rollen-Keyword
(„Inhaber: Max Mustermann"). Bei Formaten, in denen der Name **vor** der Rolle steht (z. B.
Team-Bildunterschriften wie „Marcin Brodatzki\nInhaber / Polstermeister"), wird aktuell nichts
gefunden — mögliche spätere Erweiterung, kein Bug.

**Betrieb:** Der Service wird als Teil von `frappe-crm-erp/docker-compose.yml` gebaut
(Remote-Git-Build-Context auf `ner-service/` in diesem Repo, Branch `main`) und läuft mit den
übrigen Stack-Services mit — kein separater Startbefehl nötig. Healthcheck unter
`http://ner-service:8500/health`.

---

## 7b. Adresse: Interessenten-Ebene → Deal-Übergabe

**Bewusste Architektur-Entscheidung:** Beim Import wird **keine** `CRM Organization` angelegt —
das wäre schon zu weit über den reinen Interessenten (Lead) hinaus und gehört erst in die
Phase, in der ein Mitarbeiter tatsächlich mit dem Interessenten kommuniziert und diesen manuell
zum Deal konvertiert (Frappes eigener, vorhandener Workflow). Wir bleiben konsequent auf
Interessenten-Ebene, sorgen aber dafür, dass die gesammelten Adressdaten beim späteren
Deal-Übergang nicht verloren gehen.

**Beim Lead-Import** (`crm_lead_sync.py::create_lead_address()`) wird zusätzlich zu den
lesbaren Custom-Feldern (`custom_address`/`custom_city`/`custom_country` — bleiben bestehen,
da die CRM-Vue-Oberfläche für verlinkte `Address`-Dokumente **keine UI** hat, exakt dieselbe
Lücke wie bei generischen Tags) ein echtes Frappe-`Address`-Dokument angelegt, per Dynamic
Link (`links`-Kind-Tabelle) mit dem `CRM Lead` verknüpft. Adressparsing über die bereits
vorhandene `parse_address()` in `website_scan.py`. Fehlt eines der Address-Pflichtfelder
(`address_line1`/`city`/`country`), wird **kein** Address-Dokument angelegt statt Platzhalter
zu erfinden — Ländercode-Mapping über `COUNTRY_NAMES_EN` (Frappes `Country`-Doctype nutzt
englische Namen als Primärschlüssel, anders als `COUNTRY_NAMES_DE` für die lesbaren Textfelder).

**Beim späteren Deal-Konvertieren** (manueller Schritt im CRM-Frontend, „Convert to Deal"):
Frappes eigene `CRMLead.create_organization()` legt dabei automatisch eine `CRM Organization`
an — kopiert aber nur `website`/`territory`/`industry`/`annual_revenue`, **niemals eine
Adresse** (live verifiziert: `Organization.address` bleibt sonst immer `null`, selbst wenn der
Quell-Lead eine vollständige Adresse hatte). Ein `doc_events`-Hook in `hooks.py`
(`CRM Organization` → `after_insert`, siehe `crm_lead_sync.py::link_organization_address()`)
sucht bei jeder neu angelegten Organisation per Namensabgleich (`organization_name` ==
Lead-`organization`-Text — dieselbe Abgleichslogik, die Frappe selbst für Lead↔Organisation
verwendet, da `CRM Lead` kein Link-Feld auf `CRM Organization` besitzt) nach einem passenden
Lead mit vorhandenem Address-Dokument und verknüpft dieses zusätzlich mit der neuen
Organisation (zweiter Dynamic-Link-Eintrag + `Organization.address` gesetzt).

**Live getestet** (Demo-Umgebung): Lead mit vollständiger Adresse → `Address`-Dokument beim
Import angelegt → manuelle Konvertierung zu Deal → `CRM Organization.address` korrekt gesetzt,
`Address`-Dokument zeigt danach beide Links (`CRM Lead` und `CRM Organization`).

---

## 7c. Land/Region/Stadt-Auswahl, Einträge-Limit und Live-Status-Seite (`Lead Scraper Run`)

**Hintergrund:** Ein Suchlauf ohne Eingrenzung (z. B. Region `BY` = ganz Bayern) durchsucht
alle Landkreise/kreisfreien Städte der Region und kann entsprechend lange dauern. Für einen
gezielten Test oder eine bewusst kleine Suche gibt es im Dialog "Leads suchen"
(`Lead Scraper Settings` → Button) drei **kaskadierende Auswahlfelder** statt Freitext:

| Feld | Bedeutung |
|---|---|
| Land | Deutschland/Österreich/Schweiz. |
| Region (Bundesland/Kanton) | Optionen werden bei Auswahl des Landes automatisch nachgeladen — direkt aus den `regions/<land>/*.json`-Dateien, keine zusätzliche Datenhaltung. Leer = ganzes Land durchsuchen. |
| Landkreis/Stadt | Optionen werden bei Auswahl der Region automatisch nachgeladen (aus deren Städte-/Landkreis-Liste). Leer = ganze Region durchsuchen. |
| Max. Einträge pro Suchlauf | Begrenzt, wie viele Leads **tatsächlich im CRM angelegt** werden (nicht wie viele rohe Google-Treffer geladen werden) — bezogen auf den gewählten Landkreis/Stadt, oder auf die ganze Region/das ganze Land, falls nichts ausgewählt ist. Leer = kein Limit, komplett ausschöpfen. |

**Warum kaskadierende Auswahlfelder statt Freitext:** Ursprünglich waren "Regionen" und
"Stadt" reine Textfelder. Das führte zu einem echten Fehlversuch in der Praxis: Ein
Stadt-Filter "KC" (das Kfz-Kennzeichen von Kronach) ergab null Treffer, weil das Feld die
Eingabe nur als Zeichenkette gegen den echten Ortsnamen "Kronach" abgleicht — Kfz-Kennzeichen
werden nirgends aufgelöst. Mit den drei Auswahlfeldern lässt sich nur noch aus tatsächlich
existierenden Werten wählen, ein Tippfehler oder eine falsche Annahme ist strukturell
ausgeschlossen. Die Options-Listen werden dabei **live aus den JSON-Dateien gelesen**
(`leadscraper.api.list_countries/list_regions/list_cities` → `region_browser.py`), nicht in
einen eigenen Doctype importiert — die JSON-Dateien bleiben die einzige maßgebliche Quelle
(wie schon bei Suche und CLI). Bei einer gewählten Region wird intern immer die qualifizierte
Form `Land:Region` (z. B. `DE:BY`) an die Suche übergeben — das schließt Namenskollisionen
zwischen Ländern von vornherein aus (z. B. `SH` existiert sowohl als Schleswig-Holstein in
Deutschland als auch als Schaffhausen in der Schweiz).

Wird das Limit nie erreicht (z. B. 2500 gewünscht, aber nur 800 Einträge real vorhanden),
endet die Suche einfach nach vollständiger Ausschöpfung der Auswahl — kein Fehler, nur ein
entsprechender Abschlussstatus.

> **Absicherung bleibt bestehen:** Sollte eine Land/Region-Kombination (z. B. über die CLI mit
> einem eigenen `--searchterm`) auf keine einzige Stadt passen, landet der Suchlauf sofort auf
> Status `Failed` mit einer klaren Fehlermeldung, statt unbemerkt mit lauter Nullen auf
> `Completed` zu stehen (live gefunden und gefixt: ein Testlauf mit einem nicht passenden
> Filter zeigte zunächst `Completed` bei `cities_total: 0`, ohne jeden Hinweis, dass der
> Filter ins Leere lief).

**Technisch:** Dafür laufen Suchen und Importieren **verschachtelt** ab (Stadt suchen → sofort
importieren → laufend zählen → bei Erreichen des Limits sofort abbrechen, kein weiterer
Google-Call), statt wie zuvor erst die komplette Region zu durchsuchen und erst danach zu
importieren (`google_places.py::search_leads()`s neuer `on_row`-Parameter,
`tasks.py::run()` entsprechend umgebaut). Der zweiphasige CLI-Workflow
(`leadscraper-search` + `leadscraper-import` getrennt, siehe Abschnitt 6) ist davon nicht
betroffen.

**Live-Status-Seite:** Jeder über die CRM-Oberfläche gestartete Suchlauf legt einen
`Lead Scraper Run`-Datensatz an (Frappe-Desk-Ansicht, `/app/lead-scraper-run` — kein
Custom-Vue, gleiches Muster wie `Lead Scraper Settings`) und springt nach dem Start direkt
dorthin. Er wird laufend aktualisiert (bearbeitete Städte, aktuelle Stadt,
angelegte/doppelte/übersprungene/fehlerhafte Leads, Status `Queued`/`Running`/`Completed`/
`Failed`) und bleibt als Historie aller bisherigen Suchläufe erhalten. Schlägt ein Lauf fehl
(z. B. ungültiger Region-Code, fehlender API-Key), wird das im Datensatz als `Failed` mit
Fehlermeldung vermerkt statt unbestimmt auf "Running" hängen zu bleiben — ein offen
gebliebenes Formular für einen laufenden Datensatz aktualisiert sich dabei automatisch
(Frappes eingebauter Realtime-Broadcast bei jedem `doc.save()`).

Zusätzlich zählt jeder Lauf die tatsächlichen Google-Places-API-Requests, getrennt nach
Text-Suche (`text_search_requests`) und Place Details (`details_requests`, Summe in
`api_requests_count`), sowie die ohne Abruf übersprungenen bekannten Orte
(`places_known_skipped`). `estimated_cost` ist eine Bruttoschätzung auf Basis der in den
Settings gepflegten Preise je 1.000 Abrufe — kein Live-Abruf der echten Google-Cloud-Abrechnung.

**Monatsstand und Kontingentschutz:** Die Lead Scraper Settings zeigen die Summe der Abrufe des
laufenden Monats je Aufruf-Art gegen das Gratis-Kontingent (Standard: Text-Suche 5.000,
Place Details 1.000 pro Monat, beides in den Settings anpassbar und gegen die aktuelle
Google-Preisliste zu prüfen). Die Zählung ist lokal (nur über diese App gestartete Läufe);
maßgeblich bleibt die Google Cloud Console. Ab der Warnschwelle (Standard 80 %) fragt der
Suchdialog vor dem Start nach; ist das Kontingent einer Aufruf-Art verbraucht und die Option
„Lauf bei erreichtem Kontingent sperren" aktiv, startet kein neuer Lauf. Meldet Google ein
erreichtes Tageslimit (HTTP 429), endet der Lauf als `Failed` mit klarer Meldung.

**Suchaufträge (`Lead Scraper Job`):** Ein Auftrag speichert eine Suche (Suchbegriff, Regionen,
Stadt-Filter) und arbeitet sie über mehrere Tage ab. Einstellbar sind das Ziel (neue Leads je
Durchlauf), das Tageslimit (neue Leads pro Tag), ein Tagesbudget in EUR (geschätzt, brutto, mit den
Preisen aus den Settings; ohne gepflegte Preise greift es nicht) und eine Wiederholung nach x
Wochen. Der tägliche Scheduler (`jobs.run_due_jobs`) startet pro aktivem Auftrag einen
`Lead Scraper Run`, der nur so viele Leads anlegt, wie Ziel, Tageslimit und Tagesbudget für den Tag
noch erlauben; der Button „Jetzt ausführen" reiht denselben Lauf sofort ein. Danach steht der
Auftrag auf `Active` (weiter am nächsten Tag), `Completed` (Ziel erreicht), `Exhausted` (keine
neuen Orte mehr) oder `Waiting` (Wiederholung geplant). Bei einer Wiederholung werden die Städte des
Auftrags wieder auf `Open` gesetzt; bekannte Orte kosten dank der Merkliste keinen Detail-Abruf, nur
die Text-Suche wird wiederholt. Das Budget wird nach jedem angelegten Lead geprüft, die Kosten
reiner Text-Suchen ohne neuen Lead bemerkt der Lauf erst mit dem nächsten. Ein Fehler (z. B. Google-
Tageslimit) lässt den Lauf auf `Failed` stehen, der Auftrag versucht es am nächsten Tag erneut. Die
Tageslimits in der Google Cloud Console bleiben die harte Sicherung. Bei jeder Wiederholung
liefert die Text-Suche auch den `businessStatus` bekannter Orte (ohne Place-Details-Anfrage, also ohne
Mehrkosten und ohne Kontingent): meldet Google einen bekannten Ort als `CLOSED_PERMANENTLY`, wird er in
der Merkliste als `Closed` geführt und der CRM Lead bekommt eine Notiz „Dauerhaft geschlossen“ und den
Tag `Geschlossen` (einmalig). Aktualisierung von Telefon/Webseite bleibt bewusst aus.

**Suchvarianten:** Google liefert pro Text-Suche höchstens 60 Treffer. Im Feld „Suchvarianten“ des
Auftrags steht je Zeile ein Zusatzbegriff (PLZ oder Stadtteil, z. B. `80331`). Jede Stadt wird dann
zuerst normal und danach einmal je Variante gesucht („Polsterei 80331 München Bayern“). Jede Variante
hat einen eigenen Suchstand (`Lead Scraper Search State`, Spalte „Variante“), bereits bekannte Orte
kosten keine Place-Details-Anfrage. Pro Variante und Stadt fallen bis zu 3 Text-Suchen an; das
Tageslimit bei Google (30) und das Tagesbudget begrenzen, wie viele Varianten pro Tag durchkommen,
der Rest folgt am nächsten Tag.

**Live getestet** (Demo-Umgebung): Suchlauf mit Stadt-Filter und Einträge-Limit `2` — Status
durchlief `Queued → Running → Completed`, stoppte nach exakt 2 tatsächlich angelegten Leads
(3 Orte insgesamt geprüft, nicht die ganze Stadt/Region), `api_requests_count`/
`estimated_cost` korrekt mitgezählt/berechnet. Fehlerfall (nicht passender Stadt-Filter)
separat getestet: Status landete sauber auf `Failed` mit Fehlermeldung statt lautlos
`Completed`. Kaskadierende Land/Region/Stadt-Auswahl mit qualifizierter Form (`DE:BY`,
Stadt `Kronach`) end-to-end getestet: `cities_total: 1`, `current_city: 'Kronach'`, Limit
korrekt eingehalten. Kollisionsfall `SH` (Schleswig-Holstein vs. Schaffhausen) gegengeprüft:
`DE:SH` und `CH:SH` liefern erwartungsgemäß unterschiedliche, korrekte Städtelisten.

---

## 8. Troubleshooting

- **`502 Bad Gateway` nach `backend`-Neustart:** `nginx` (`frontend`) cached die
  `backend`-IP beim eigenen Start. Nach jedem `backend`/`websocket`-Neustart auch `frontend`
  neu starten. Details: `frappe-crm-erp/docs/install.md`, Abschnitt 9a.
- **`leadscraper-import --input pfad.json` findet die Datei nicht:** absoluten Pfad verwenden
  (siehe Abschnitt 6).
- **Neue App-Codeänderung erscheint nicht im laufenden Container:** Bei Weg A (Image) ist ein
  Rebuild nötig (Abschnitt 3); bei Weg B (Dev-Mount) reicht ein Service-Neustart. Bei einer
  reinen `apps.json`-Änderung ohne neuen `CACHE_BUST` würde Docker das alte Ergebnis
  stillschweigend weiterverwenden — `build.sh` erzwingt das automatisch, siehe
  `frappe-crm-erp/README.md`, Abschnitt 6.
- **`ModuleNotFoundError: No module named 'leadscraper'` nach manuellem Kopieren in den
  Container:** Die laufenden `backend`/`websocket`/Queue-Prozesse cachen den Modul-Stand ab
  Start — nach Codeänderungen im Container (Weg B) den betroffenen Service neu starten.
- **Inhaber-Erkennung liefert nur noch Regex-Ergebnisse (nie NER):** `ner-service` prüfen
  (`docker compose ps ner-service`, `docker compose logs ner-service`). Das ist kein Fehler im
  eigentlichen Sinn — `extract_owner()` fällt bewusst automatisch auf die Regex zurück, wenn
  der Dienst nicht erreichbar ist (siehe Abschnitt 7a) — aber ein Hinweis, dass der Container
  neu gestartet/gebaut werden sollte.

---

## 9. Architektur & Entscheidungshistorie

Vollständige Architektur-Entscheidungen, Feld-Mapping-Herleitung und Verlauf:
`Projekt.md` in diesem Repo sowie Issue
[`Frappe-Projekte/LeadScraper-Google#1`](http://forgejo.localdomain/Frappe-Projekte/LeadScraper-Google/issues/1).

<!-- docs/install.md - LeadScraper-Google - ENDE -->
