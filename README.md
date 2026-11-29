# Abiturklausuren-Archiv

Web-App zum Einsehen und Durchsuchen alter Abiturklausuren eines NRW-Gymnasiums. Schülerinnen
und Schüler suchen per Zugangscode gezielt nach Aufgaben zu einem Thema; Lehrkräfte laden
eigene Klausuren hoch und zerlegen sie in einem geführten Editor in Aufgaben und
Teilaufgaben; Admins importieren größere Bestände, pflegen Themen nach und verwalten Konten.

Die inhaltliche Zerlegung und Kategorisierung alter Klausuren geschieht **offline** mit
Claude Code (Werkzeug im Ordner [`zerlegung/`](zerlegung/README.md)); die App selbst ruft zur
Laufzeit keinerlei KI-Dienst auf.

## Funktionsumfang

- **Suche & Themenbrowser**: Volltextsuche (inkl. unscharfer Trefferfindung) sowie ein
  Themenbaum je Fach, beides auf Ebene einzelner Teilaufgaben, gruppiert nach Klausur, mit
  Link zur passenden PDF-Seite.
- **Rollen**: Schüler/innen (nur Zugangscode, kein Konto), Lehrkräfte (E-Mail + Passwort,
  Freischaltung durch einen Admin) und Admins (Lehrkräfte mit Admin-Recht).
- **Nachschreibklausuren-Schutz**: zentral an einer Stelle geregelte Sichtbarkeit – Schüler/
  innen bekommen Nachschreibklausuren unter keinen Umständen zu sehen, jeder Zugriff einer
  Lehrkraft wird protokolliert.
- **Lehrkraft-Editor**: eigene Klausuren hochladen (auch als mehrere PDF-Dateien, die
  serverseitig zu einem Gesamt-PDF zusammengeführt werden), Aufgaben/Teilaufgaben per
  Bereichsmarkierung auf der PDF-Seite anlegen, regelbasierte Vorschläge für Anforderungs­
  bereich und Themen, Freigabe-Workflow durch einen Admin.
- **Admin-Import**: größere Klausurbestände per ZIP-Paket einspielen (Validierung gegen
  JSON-Schemata, Vorschau, eine einzige Datenbanktransaktion, Protokoll).
- **Themen-Pflege**: Admins können Themen/Operatoren/Anforderungsbereich jeder Teilaufgabe
  nachträglich korrigieren – einzeln oder als Massenbearbeitung je Fach – inklusive
  Änderungsprotokoll.
- **Konten endgültig löschen**: Lehrkraft-Konten werden anonymisiert (nicht gelöscht), damit
  Protokolle auswertbar bleiben; Zugangscodes können vollständig entfernt werden.

Die vollständige, verbindliche Spezifikation (Datenmodell, Sicherheitsregeln, Konventionen,
Phasenplan) steht in [`CLAUDE.md`](CLAUDE.md) – das ist die Arbeitsanweisung für Claude Code
in diesem Projekt und zugleich die ausführlichste Dokumentation.

## Tech-Stack

Python 3.12 · Django 5.x · PostgreSQL 16 · HTMX · Tailwind CSS 4 (Standalone-CLI, kein
Node/npm nötig) · PyMuPDF/OCRmyPDF für PDF-Verarbeitung · `uv` für Abhängigkeiten ·
Docker Compose für lokale Entwicklung und Produktion · Gunicorn + WhiteNoise im Deployment.

## Schnellstart (lokale Entwicklung)

```sh
cp .env.example .env     # Werte bei Bedarf anpassen, insbesondere DJANGO_SECRET_KEY
docker compose up -d --build
```

Die App läuft danach unter `http://localhost:3043`. Beim ersten Start migriert
`docker/entrypoint.sh` automatisch die Datenbank und baut das Tailwind-CSS.

Ersten Admin-Account anlegen: unter `/lehrkraft/registrieren/` registrieren – die **erste**
Registrierung im System wird automatisch freigeschaltet und erhält Admin-Recht (siehe
`app/accounts/forms.py`). Alle weiteren Registrierungen bleiben „ausstehend“, bis ein Admin
sie im Adminbereich freischaltet.

### Ohne Docker (z. B. für `manage.py`-Befehle)

```sh
uv sync
uv run python app/manage.py migrate
uv run python app/manage.py runserver
```

Postgres muss dafür erreichbar sein (z. B. per `docker compose up -d db`); `DATABASE_URL`
in `.env` ggf. von `db` auf `localhost` ändern (siehe Kommentar in `.env.example`).

### Frontend-Build

Tailwind wird über ein Standalone-Binary gebaut, kein Node/npm nötig:

```sh
scripts/tailwindcss.sh -i app/tailwind/input.css -o app/static/css/tailwind.css --watch
```

Die Markenfarben sind als Tailwind-Theme-Farben in `app/tailwind/input.css` hinterlegt
(`brand-dark`, `brand-blue`, `brand-pink`, `brand-bg`); Details und Verwendungsregeln stehen
in `CLAUDE.md` unter „Konventionen“.

## Tests & Linting

```sh
uv run pytest
uv run ruff check .
uv run ruff format .
```

Nach jeder abgeschlossenen Phase müssen alle Tests grün sein (siehe CLAUDE.md).

## Klausuren importieren

Größere Bestände kommen als ZIP-Paket (Format siehe `schema/klausur.schema.json` und
CLAUDE.md, Abschnitt „Inhalte: Offline-Zerlegung + Import“) entweder über den Adminbereich
hoch oder per Management-Command für den Erstbestand:

```sh
uv run python app/manage.py import_paket pfad/zum/paket.zip
```

Die eigentliche Zerlegung einer gescannten/digitalen Klausur in Aufgaben und Teilaufgaben
übernimmt Claude Code offline über den Ordner `zerlegung/` (siehe dessen eigenes
[README](zerlegung/README.md)) – die Web-App importiert nur fertige, bereits geprüfte Daten.

## Projektstruktur

```
app/                 # Django-Projekt (eigene Apps: accounts, archiv, adminbereich,
                      # importer, editor; siehe CLAUDE.md für Details je App)
zerlegung/            # Werkzeug für Claude Code, nicht Teil der Web-App
schema/               # JSON-Schemata, von App und zerlegung/ gemeinsam genutzt
docker/               # Dockerfile, Entrypoint, Produktions-nginx-Snippet, DEPLOYMENT.md
scripts/              # Tailwind-Build, Backup/Restore
```

## Deployment

Produktionsbetrieb (Hetzner, hinter bestehendem Nginx Proxy Manager) inklusive Backups ist
in [`docker/DEPLOYMENT.md`](docker/DEPLOYMENT.md) beschrieben.

## Weiterführende Dokumentation

- [`CLAUDE.md`](CLAUDE.md) – verbindliche Spezifikation: Datenmodell, Sicherheitsregeln
  (insbesondere zu Nachschreibklausuren), Konventionen, vollständiger Phasenplan.
- [`zerlegung/README.md`](zerlegung/README.md) – Arbeitsanweisung für die offline
  durchgeführte Zerlegung von Klausuren.
- [`docker/DEPLOYMENT.md`](docker/DEPLOYMENT.md) – Produktions-Setup, Updates, Backups.
