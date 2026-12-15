---
name: leadscraper-google-status
description: "Repo ist auf das neue Forgejo umgezogen, CI nach Standard; App läuft nur in der Demo, keine Produktivumgebung"
updated: 2026-12-15
---

## Aktueller Stand — 2026-12-15

**Aktives Issue:** keines. Alle vereinbarten Issues sind umgesetzt (zuletzt Suchvarianten je Stadt und der Check auf dauerhaft geschlossene Orte).
**Nächster Schritt:** Keiner vereinbart. Ein echter mehrtägiger Lauf eines Suchauftrags über Nacht wurde noch nicht beobachtet. Getestet sind „Jetzt ausführen", Tageslimit, Ziel/Waiting, Wiederholung und Varianten.
**Blocker / Offene Fragen:** Siehe „Offene Themen". Eine Produktivumgebung gibt es noch nicht, die App läuft nur in der Demo.
**Stolperfallen:** Die technischen Stolperfallen stehen in `docs/stolperfallen.md`. Die Historie wurde am 2026-12-15 neu begonnen; frühere Commits, PRs und die Tags `v2026-11-1` bis `v2026-11-3` gibt es nur im alten Repo.

## Offene Themen

### Kosten und Kontingent bei Google

Die Einordnung der SKUs (Text-Suche Pro, Details Enterprise) und die Gratis-Kontingente sind noch nicht gegen echte Kosten-Daten bestätigt.

**Warum:** Die Monatszählung der App ist lokal, maßgeblich ist die Cloud Console.
**Anwenden:** In der Cloud Console unter Abrechnung → Berichte nach SKU prüfen, sobald Kosten-Daten da sind, und die Kontingente (5.000 und 1.000) gegen die aktuelle Preisliste halten.

### Testdaten in der Demo-Site

Leads aus mehreren Testläufen und ein Suchauftrag mit Wiederholung liegen bewusst in der Demo-Site (Entscheidung vom 2026-11-22).

**Warum:** Sie dienen als Testgrundlage für die Wiederholung und die Varianten.
**Anwenden:** Beim Aufräumen zuerst `Organization.address` leeren, dann Adresse, Organisation, Notizen und zuletzt den Lead löschen (siehe `docs/stolperfallen.md`).

### Verweis im Stack und Tags

Der Stack `frappe-crm-erp` zieht die App über `apps.json` aus diesem Repo. Das Repo hat nach dem Umzug noch keinen Tag.

**Warum:** Neue Historie, der letzte Stand war `v2026-11-3`.
**Anwenden:** Den Tag `v2026-12-1` setzen. Im Stack `apps.json` und den `ner-service`-Build-Kontext in `docker-compose.yml` auf die GitHub-URL umstellen. Das Repo ist auf GitHub öffentlich, damit der Build ohne Token und ohne das interne Forgejo läuft.

### Versionen der CI-Werkzeuge

Ruff, pytest, pip-audit, Gitleaks, Trivy, Semgrep und das Job-Image sind in `.forgejo/` fest eingetragen (mit Prüfsummen).

**Warum:** Feste Versionen, mindestens zwei Wochen alt. Dependabot meldet diese Einträge nicht.
**Anwenden:** Von Hand aktualisieren, Prüfsummen mit anpassen.

## Streng beachten (prüft kein Test)

- Gemergte, nicht mehr gebrauchte Branches immer löschen (lokal, Forgejo, GitHub). Das GitHub-MCP kann keine Branches löschen, der Push-Mirror entfernt sie beim nächsten Sync.
- Gratis-Kontingent: nur **1.000 Abrufe pro Monat und Aufruf-Art** (Enterprise-Felder), nicht 10.000. Ein Google-Budget warnt nur; hart begrenzen nur die Tageslimits in der Console.
- API-Schlüssel und Zugangsdaten nie in Dateien, Git oder Chat. Der Schlüssel liegt nur in den Settings der Site und wird vom User selbst eingetragen.
- Datenbankmigrationen nur nach ausdrücklicher Bestätigung; Neuanfänge immer auf eigenem Branch.
- Nach jeder Python-Änderung `docker restart` von `backend`, `websocket`, `queue-short`, `queue-long`, `scheduler`, danach `frontend`.
- Eine Stadt mit Suchstand `Done` wird nie wieder durchsucht. Soll sie erneut laufen, den Eintrag in `Lead Scraper Search State` auf `Open` setzen.
- Die Monatszählung ist lokal (nur Läufe dieser App); maßgeblich bleibt die Cloud Console. Das Tagesbudget der Suchaufträge rechnet brutto und greift nur mit gepflegten Preisen in den Settings.
- Das Repo ist auf GitHub **öffentlich** (Entscheidung 2026-12-15), weil der Stack-Build es ohne Token von dort lädt. Keine Secrets committen.
