<!-- docs/Config-Google-API.md - LeadScraper-Google - START -->
# Google Places API Key einrichten

Der LeadScraper braucht einen Google Places API Key (**„Places API (New)"**, nicht die alte
Places API). Diese Anleitung deckt Anlage in der Google Cloud Console und Eintragen in Frappe ab.

---

## 1. Google-Cloud-Projekt

1. [Google Cloud Console](https://console.cloud.google.com) öffnen, mit dem gewünschten
   Google-Account einloggen.
2. Oben im Projekt-Auswahlmenü ein bestehendes Projekt wählen oder **„Neues Projekt"**
   anlegen (eigenes Projekt empfohlen, sauber getrennt von anderen Google-Diensten).

## 2. Abrechnung (Billing) aktivieren

Die Places API (New) verlangt ein mit Zahlungsmethode verknüpftes Billing-Konto, auch wenn
Google ein monatliches Freikontingent gewährt.

- **Billing → Link a billing account** (falls noch keins existiert: neues Billing-Konto
  anlegen, Zahlungsmethode hinterlegen).
- Empfehlung: Ein **Budget-Alert** einrichten (Billing → Budgets & alerts), damit eine
  E-Mail kommt, bevor unerwartet hohe Kosten entstehen — insbesondere bei großflächigen
  Regionen-Suchen (z. B. `--regions DE` = alle 16 Bundesländer).

## 3. Places API (New) aktivieren

1. **APIs & Services → Library**.
2. Nach **„Places API (New)"** suchen (nicht „Places API" ohne „(New)" — das ist die
   veraltete Version, mit der dieses Projekt nicht kompatibel ist).
3. **Enable** klicken.

## 4. API Key erstellen

1. **APIs & Services → Credentials → + Create Credentials → API key**.
2. Der Key wird sofort angezeigt — direkt kopieren und sicher merken (z. B. temporär in
   einen Passwortmanager, **nicht** in eine Datei in diesem Repo oder eine `.env`).

## 5. API Key einschränken (empfohlen)

Direkt nach der Erstellung auf **„Edit API key"**:

- **API restrictions** → „Restrict key" → nur **„Places API (New)"** auswählen. Verhindert,
  dass der Key für andere Google-Dienste missbraucht werden kann, falls er je durchsickert.
- **Application restrictions**: Bei festem Server mit fester ausgehender IP kann zusätzlich
  auf „IP addresses" eingeschränkt werden. Bei wechselnden/dynamischen IPs (z. B. lokale
  Entwicklung) diese Option auslassen — sonst schlägt jede Suche mit `REQUEST_DENIED` fehl.

## 6. Kosten im Griff behalten

Google berechnet die Places API (New) pro Request (Text-Search + Place-Details, siehe
[Preisseite](https://developers.google.com/maps/billing-and-pricing/pricing)). Zwei Stellschrauben
in **Lead Scraper Settings** helfen, den Verbrauch zu steuern:

- **Max. Ergebnisse pro Stadt**: begrenzt, wie viele Places-Details-Requests pro Stadt
  maximal ausgelöst werden.
- Für erste Tests immer `--limit-cities` und/oder `--dry-run` beim CLI-Aufruf nutzen (siehe
  `docs/install.md`, Abschnitt 6) — `--dry-run` löst **keine** Google-Requests aus, zeigt nur
  die geplanten Städte-Suchen.

## 7. Key in Frappe eintragen

1. Eingeloggt im Frappe-Desk (`http://crm.localdomain:8080` lokal, live entsprechend der
   Domain): direkt **`/app/lead-scraper-settings`** aufrufen, oder oben in der Suchleiste
   **exakt** „Lead Scraper Settings" eingeben.

   > **Verwechslungsgefahr:** Der Eintrag unter *DocType → Lead Scraper Settings* ist der
   > **Schema-Editor** (Felddefinitionen) — dort lässt sich kein Wert eintragen. Das echte
   > Formular ist die eigenständige Seite `/app/lead-scraper-settings` bzw. der
   > Suchleisten-Treffer „Lead Scraper Settings" **ohne** Listen-Symbol.

2. **Google API Key** einfügen, speichern. Der Wert wird verschlüsselt in der
   Site-Datenbank abgelegt (siehe `docs/install.md`, Abschnitt 2 — nicht in diesem Repo, nicht
   in einer `.env`-Datei).

## 8. Testen

```bash
docker compose exec backend bench --site crm.localdomain leadscraper-search \
  --query "Polsterei" --regions BY --limit-cities 1 --dry-run
```

Läuft das ohne Fehler (`Kein Google API Key in Lead Scraper Settings hinterlegt.` sollte
**nicht** mehr erscheinen), ist der Key korrekt hinterlegt.

<!-- docs/Config-Google-API.md - LeadScraper-Google - ENDE -->
