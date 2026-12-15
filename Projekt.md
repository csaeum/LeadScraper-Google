# Lead Scraper (Frappe CRM) — Architektur & Planung

**Projektverzeichnis:** `/Frappe-Projekte/LeadScraper-Google`

## Ziel

Kleine und mittlere Betriebe (Polstereien, Sattlereien, Autotuner, etc.) in DE/AT/CH über die Google Places API finden, die Webseiten validieren und die Leads per API direkt in **Frappe CRM** importieren — kein CSV-Fallback, kein Mautic.

---

## Dateistruktur

```
LeadScraper-Google/
├── config.json                  # API-Keys, globale Einstellungen
├── requirements.txt
├── search_leads.py              # Skript 1: Suche via Google Places API
├── import_leads.py              # Skript 2: Validierung + Frappe-CRM-Import
│
└── regions/                     # Regionen-Verzeichnis (unverändert aus altem Projekt übernommen)
    ├── DE/
    │   ├── BY.json              # Bayern (alle Landkreise + kreisfreie Städte)
    │   ├── BW.json              # Baden-Württemberg
    │   ├── NRW.json             # Nordrhein-Westfalen
    │   ├── NI.json              # Niedersachsen
    │   ├── HE.json              # Hessen
    │   ├── RP.json              # Rheinland-Pfalz
    │   ├── SN.json              # Sachsen
    │   ├── ST.json              # Sachsen-Anhalt
    │   ├── TH.json              # Thüringen
    │   ├── BB.json              # Brandenburg
    │   ├── MV.json              # Mecklenburg-Vorpommern
    │   ├── SL.json              # Saarland
    │   ├── SH.json              # Schleswig-Holstein
    │   ├── BE.json              # Berlin
    │   ├── HB.json              # Bremen
    │   └── HH.json              # Hamburg
    ├── AT/
    │   ├── W.json
    │   ├── NOE.json
    │   ├── OOE.json
    │   ├── STM.json
    │   ├── TIR.json
    │   ├── KTN.json
    │   ├── SBG.json
    │   ├── VBG.json
    │   └── BGL.json
    └── CH/
        ├── ZH.json
        ├── BE_CH.json
        ├── LU.json
        ├── AG.json
        ├── SG.json
        ├── VD.json
        ├── GE.json
        └── ...                  # alle 26 Kantone
```

> Hinweis: Es wird bewusst **keine docker-compose.yml** in diesem Projekt mitgeliefert. Die Frappe-CRM-Instanz läuft als eigene, bestehende Docker-Umgebung; dieses Projekt verbindet sich nur darauf.

---

## Format der Region-JSON-Dateien

Unverändert aus dem alten Projekt übernommen:

```json
{
  "name": "Bayern",
  "code": "BY",
  "land": "DE",
  "staedte": [
    "München",
    "Nürnberg",
    "Augsburg",
    "..."
  ]
}
```

---

## CLI-Verwendung (geplant)

```bash
# Einzelnes Bundesland
python search_leads.py --query "Polsterei" --regions BY

# Mehrere Bundesländer
python search_leads.py --query "Sattlerei" --regions BY BW NRW

# Ganzes Land (alle Bundesländer)
python search_leads.py --query "Autotuner" --regions DE

# Länderübergreifend gemischt
python search_leads.py --query "Polsterei" --regions DE AT CH
```

**Logik (unverändert):**
- `DE` → lädt alle 16 Bundesland-Dateien
- `AT` → lädt alle 9 Bundesland-Dateien
- `CH` → lädt alle 26 Kantons-Dateien
- `BY`, `BW` etc. → lädt nur die jeweilige Datei

---

## Datenquellen für die Regionen-Dateien

| Land | Quelle | Format | Lizenz |
|------|--------|--------|--------|
| DE | Statistisches Bundesamt (Destatis) — Gemeindeverzeichnis | CSV | Öffentlich / dl-de/by-2-0 |
| AT | Statistik Austria — Gebietsstand | CSV | Öffentlich |
| CH | Bundesamt für Statistik (BFS) — Gemeindeverzeichnis | XLSX/CSV | Öffentlich |

---

## config.json (Struktur)

```json
{
  "google": {
    "api_key": "DEIN_GOOGLE_PLACES_API_KEY"
  },
  "frappe_crm": {
    "base_url": "http://<docker-service-name>:8000",
    "api_key": "DEIN_FRAPPE_API_KEY",
    "api_secret": "DEIN_FRAPPE_API_SECRET"
  },
  "search": {
    "language": "de",
    "max_results_per_city": 100,
    "delay_between_requests": 0.5
  }
}
```

- Kein Username/Passwort (wie bei Mautic), sondern **API Key + API Secret** (Frappe-Standard, per Nutzerprofil generiert).
- `base_url` zeigt auf den internen Docker-Servicenamen, da die API nicht nach außen geöffnet ist — Kommunikation läuft komplett über das gemeinsame Docker-Netzwerk.

---

## Skript 1 — search_leads.py

**Aufgabe:** Google Places API abfragen, Ergebnisse in CSV speichern. (Unverändert zum alten Projekt.)

**Ablauf:**
1. Regionen-Argument auflösen → passende JSON-Dateien aus `regions/` laden
2. Pro Stadt: Text Search API aufrufen (bis zu 5 Seiten × 20 = 100 Ergebnisse)
3. Dauerhaft geschlossene Betriebe (`CLOSED_PERMANENTLY`) filtern
4. Duplikate via `place_id` deduplizieren (auch länderübergreifend)
5. Ergebnisse in CSV schreiben (dient hier nur als Zwischenspeicher für Skript 2, kein CSV-Import mehr)

**CSV-Ausgabe-Felder:**
`place_id, name, adresse, telefon, website, business_status, bewertung, anzahl_bewertungen, google_maps_url, land, bundesland, stadt, gefunden_am`

---

## Skript 2 — import_leads.py

**Aufgabe:** CSV aus Skript 1 validieren und **direkt per API** in Frappe CRM importieren.

**Ablauf:**
1. CSV aus Skript 1 einlesen
2. **Website-Check:** HTTP-Request auf die Website
    - Status 200 → aktiv → weiter mit Impressum-Scan
    - Timeout / 4xx / 5xx / keine Website → als "tote Website" markieren → wird gemäß Regel unten behandelt
3. **Impressum-Scan** (bei erreichbarer Website): siehe eigener Abschnitt unten — Daten haben Vorrang vor Google-Places-Daten
4. **Ohne-Website-Regel:**
    - Hat E-Mail (aus Google Places) → ohne Website importieren
    - Weder Website noch E-Mail → überspringen
5. **Frappe-CRM-Duplikatsprüfung:** bestehenden Lead per **E-Mail-Adresse ODER Firmenname** suchen
    - Gefunden → **keine Feldaktualisierung**, stattdessen **Notiz/Kommentar anhängen**: "Erneut gefunden am TT.MM.JJJJ"
    - Nicht gefunden → neuen **Lead** (Rohkontakt, unqualifiziert) anlegen
6. **Tags setzen:**
    - Ein Tag aus dem `--query`-Begriff (z. B. `Polsterei`) — wird automatisch angelegt, falls noch nicht vorhanden
    - Ein Tag je Region-Code aus `--regions` (z. B. `BY`), zusätzlich bei Landes-Sammelsuche (`DE`/`AT`/`CH`) der übergeordnete Landes-Tag
    - Keine kombinierten oder ausgeschriebenen Tag-Namen (kein "Polstereien BY" oder "Bayern") — nur getrennte, wiederverwendbare Einzel-Tags
7. **Lead Source:** fest auf `Google Business` gesetzt
8. **Lead Owner:** bleibt beim Import leer, wird erst bei Bearbeitung durch Mitarbeiter gesetzt
9. Alle Ergebnisse (importiert / übersprungen / Notiz angehängt / Fehler) in Ergebnis-CSV protokollieren

**Parameter:**
```bash
python import_leads.py \
  --input polstereien_20250514.csv \
  --query "Polsterei"
```

---

## Frappe CRM Lead-Feld-Mapping

Grundsatz: **zuerst Standardfelder nutzen**, nur bei fehlendem Standardfeld ein eigenes Custom-Feld anlegen (kein Feld-Wildwuchs).

| CSV-Feld | Frappe CRM Lead-Feld | Typ |
|----------|----------------------|-----|
| name | `organization` | Standard |
| telefon | `mobile_no` | Standard |
| website | `website` | Standard |
| adresse | `custom_address` (lesbarer Volltext) **+** echtes `Address`-Dokument (per Dynamic Link an den Lead) | Custom-Feld + Standard-Doctype |
| stadt | `custom_city` | **Neues Custom-Feld** |
| land | `custom_country` | **Neues Custom-Feld** |
| E-Mail (aus Impressum oder Google) | `email` | Standard |
| Inhaber-Name (aus Impressum) | `lead_name` | Standard |
| google_maps_url | `custom_google_maps_url` | **Neues Custom-Feld** |
| bewertung | `custom_google_rating` | **Neues Custom-Feld** |
| Suchbegriff / Region | Tags | Frappe-Standard-Tag-System (many-to-many) |
| Quelle | `source` = `"Google Business"` | Standard |

> **Korrektur ggü. ursprünglicher Planung:** `CRM Lead` (Frappe-CRM-eigener Doctype, nicht der generische Frappe-Contact) hat **keine** Adressfelder (`address_line1`/`city`/`country`) — verifiziert am laufenden Schema. Adresse liegt daher doppelt vor: lesbar als Custom-Text-Felder (die CRM-Vue-Oberfläche hat für verlinkte `Address`-Dokumente keine UI, ähnlich wie bei Tags) **und** strukturiert als echtes `Address`-Dokument. `CRM Lead` selbst hat auch kein Link-Feld auf `CRM Organization` — die Verknüpfung Lead↔Organisation ist in Frappe CRM grundsätzlich ein reiner Namensabgleich (`organization_name`), kein Fremdschlüssel; das gilt für Frappes eigene Lead→Deal-Konvertierung genauso wie für unsere Adress-Übernahme (siehe unten). Details: `docs/install.md`, Abschnitt „Adresse: Interessenten-Ebene → Deal-Übergabe".

---

## Impressum-Scan — Logik (Skript 2, unverändert übernommen)

1. Website-URL aufrufen
2. Nach typischen Impressum-Links suchen: `/impressum`, `/imprint`, `/kontakt`, `/ueber-uns`
3. Auf der Impressumsseite extrahieren:
    - **E-Mail-Adresse** (primäres Ziel)
    - **Inhaber-Name** (Einzelunternehmer / GmbH-Geschäftsführer)
    - **Vollständige Adresse** (zum Abgleich mit Google-Daten)
4. Impressum-Daten haben **Vorrang** vor Google-Places-Daten beim Import

---

## Import-Logik Skript 2 — Entscheidungsbaum

```
Eintrag aus CSV
│
├── In Frappe CRM bereits vorhanden (per E-Mail ODER Firmenname)?
│   └── JA → Notiz "Erneut gefunden am TT.MM.JJJJ" anhängen → fertig (kein Feld-Update)
│
├── Hat Website?
│   ├── JA → Website erreichbar (HTTP 200)?
│   │         ├── JA → Impressum scannen → Daten anreichern → Lead anlegen (Tags + Source setzen)
│   │         └── NEIN → als "tote Website" markieren → überspringen
│   │
│   └── NEIN → Hat E-Mail (aus Google Places)?
│               ├── JA → ohne Website als Lead anlegen (Tags + Source setzen)
│               └── NEIN → überspringen
```

---

## Getroffene Entscheidungen (gegenüber altem Mautic-Projekt)

| Punkt | Entscheidung |
|-------|-------------|
| Zielsystem | Frappe CRM (nicht ERPNext-CRM-Modul, da dieses laut Frappe zur Deprecation ansteht) |
| Übergabe an ERPNext | Später über Frappe-CRM-eigene ERPNext-Integration beim Deal-Abschluss (nicht Teil dieses Projekts) |
| Import-Weg | Ausschließlich direkt per API, kein CSV-Fallback/-Import |
| docker-compose | Wird in diesem Projekt **nicht** mitgeliefert — Frappe-Instanz läuft separat, Anbindung über bestehendes Docker-Netzwerk |
| Auth | API Key + API Secret (Frappe-Standard) statt Username/Passwort |
| Ziel-Objekt in Frappe CRM | Lead (Rohkontakt), nicht Deal/Opportunity |
| Duplikatsprüfung | E-Mail-Adresse ODER Firmenname |
| Bei Duplikat gefunden | Keine Aktualisierung — nur Notiz "Erneut gefunden am ..." anhängen |
| Impressum-Scan | Unverändert übernommen, Vorrang vor Google-Places-Daten |
| Firmen ohne Website | E-Mail vorhanden → importieren. Weder Website noch E-Mail → überspringen |
| Website-Erreichbarkeit | Nur HTTP 200 gilt als aktiv; sonst überspringen |
| Kategorisierung | Tags statt Custom-Feld (mehrfach zuweisbar), automatisch neu angelegt falls nicht vorhanden |
| Tag-Struktur | Getrennte Tags für Suchbegriff und Region-Code (kein kombinierter String, kein ausgeschriebener Name) |
| Lead Source | Fest auf "Google Business" |
| Lead Owner | Bleibt beim Import leer |
| Custom-Felder | Für `google_maps_url`, `google_rating`, `address`, `city`, `country` (keine Standardfelder auf `CRM Lead` vorhanden) — alle anderen Standardfelder nutzen |
| Regionen-Struktur | 1:1 aus altem Projekt übernommen |
| Inhaber-Erkennung | Regex primär (strukturell streng, liefert nie Unsinn), spaCy-Mini-Dienst (`ner-service/`, eigener Container) nur als gefilterte Zweitmeinung wenn Regex leer bleibt |
| Adresse | Bleibt bewusst auf Interessenten-(Lead-)Ebene: lesbare Custom-Felder + echtes `Address`-Dokument per Dynamic Link am Lead. Keine `CRM Organization` wird beim Import angelegt (das wäre zu weit über den reinen Interessenten hinaus) — ein `doc_events`-Hook trägt die vorhandene Adresse erst beim späteren, manuellen Deal-Konvertieren automatisch an die dabei von Frappe selbst erzeugte `CRM Organization` weiter (die das sonst nie tut, verifiziert live: `Organization.address` bleibt sonst `null`) |
| Such-Limit | "Max. Einträge pro Suchlauf" begrenzt tatsächlich **angelegte** Leads (nicht durchsuchte Städte) — Suche/Import laufen dafür verschachtelt (Stadt für Stadt, sofortiger Abbruch bei Erreichen des Limits), damit ein kleiner Test nicht erst eine ganze Region durchsuchen muss |
| Suchlauf-Status | Eigener Doctype `Lead Scraper Run` (Frappe-Desk, kein Custom-Vue) protokolliert jeden Suchlauf live: Fortschritt, Lead-Zähler, tatsächliche Google-API-Request-Anzahl, geschätzte Kosten (eigener Preis-pro-Request-Schätzwert, keine Live-Google-Cloud-Abrechnung) |

---

## Versionierung (Tags)

Ab jetzt werden Releases nach dem Schema **`vJJJJ-MM-X`** getaggt:

- `JJJJ` = Jahr
- `MM` = Monat
- `X` = laufende Nummer der Version innerhalb des Monats

Beispiel: `v2026-11-1` ist die erste Version im November 2026, `v2026-11-2` die zweite.

---

## Upstream-Referenzen (Frappe)

| Komponente | GitHub | Doku |
|------------|--------|------|
| Frappe ERPNext | https://github.com/frappe/erpnext | https://docs.frappe.io/ |
| Frappe CRM | https://github.com/frappe/crm | https://docs.frappe.io/ |
| Frappe Framework / allgemeine Doku | — | https://docs.frappe.io/ |

---

## Offene Punkte

- [ ] `generate_regions.py` — falls noch nicht vorhanden, aus altem Projekt übernehmen
- [ ] Genauer Docker-Servicename/Port der Frappe-CRM-Instanz für `base_url` final eintragen
- [ ] Frappe-API-Endpunkte für Tag-Erstellung/-Zuweisung und Notiz-Anhang (Comment) final festlegen
