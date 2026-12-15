<!-- CICD-Actions.md - LeadScraper-Google - START -->
# CI/CD – LeadScraper-Google

Self-hosted Forgejo, möglichst ohne externe Actions (Runner-Abhängigkeiten gering halten).
Pipeline nur als echtes Gate – kein Job-Theater.

## Pipeline (`.forgejo/workflows/ci.yml`)

Läuft bei jedem Push und bei Pull Requests auf `main`. Checkout per `git clone` (kein `uses:`).

- **`lint`:** Ruff (Linter und Formatter, Konfiguration in `pyproject.toml`) und Syntax von JSON, TOML und YAML.
- **`tests`:** pytest.
- **`abhaengigkeiten` und `abhaengigkeiten-ner`:** `pip-audit` für die Frappe-App (`pyproject.toml`) und für den `ner-service`.
- **`sicherheit`:** Gitleaks (komplette Historie), Trivy (Schwachstellen, Fehlkonfiguration, Secrets) und Semgrep mit festen Versionen und Prüfsummen. Fehlalarme nur gezielt ausnehmen, mit Begründung (siehe `AI-Rules-MD` → `git.md`).

Es gibt bewusst keinen Release-Job: Die App wird vom Stack `frappe-crm-erp` per `apps.json` aus dem Branch `main` gebaut, es wird kein Paket ausgeliefert.

## GitHub (zweite Prüfstufe)

`.github/workflows/release.yml` läuft nur bei Release-Tags `vJJJJ-MM-X` (CodeQL für Python und die Workflows, nur bei öffentlichem Repo). `.github/dependabot.yml` meldet neue Versionen für pip, den `ner-service` (Docker) und die Actions. Dependabot-PRs sind nur Hinweise, Updates setzt du auf Forgejo um (der Push-Mirror löscht GitHub-Branches).

## Secrets / Variablen

Keine eigenen nötig. `secrets.GITHUB_TOKEN` stellt Forgejo automatisch bereit (Checkout).

## Tag setzen

Nach dem Merge in `main`:

```bash
git fetch --tags
git tag --list "v$(date +%Y-%m)-*" --sort=-version:refname
git tag -a v2026-12-1 -m "Release v2026-12-1"
git push origin v2026-12-1
```

Die Nummer am Ende zählt die Releases im Monat und beginnt jeden Monat neu bei 1.

## Hinweis

Vor jedem Push die Jobs lokal 1:1 nachstellen (`scripts/ci-local.sh`, braucht `FORGEJO_RUNNER=<Pfad>`) – nicht „blind" pushen und testen. Scheitert im Job `sicherheit` der Download der Werkzeuge per `curl: (28)`, ist das ein Netzwerkproblem: Lauf neu starten, nichts am Code ändern.
<!-- CICD-Actions.md - LeadScraper-Google - ENDE -->
