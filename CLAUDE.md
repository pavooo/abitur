# Abiturklausuren-Archiv

Web-App zum Einsehen und Durchsuchen alter Abiturklausuren eines NRW-Gymnasiums.
Die Klausuren werden **offline** (mit Claude Code, Ordner `zerlegung/`) in Aufgaben und
Teilaufgaben zerlegt und kategorisiert und anschließend als statisches Import-Paket in die
App übernommen. Zunächst nur Mathematik; die Architektur muss weitere Fächer **ohne
Codeänderung** unterstützen (neues Fach = Anlegen im Adminbereich + Import).

---

## Tech-Stack
- Python 3.12, Django 5.x, PostgreSQL 16
- Abhängigkeiten: `uv` (pyproject.toml + uv.lock)
- Frontend: Django-Templates + HTMX + Tailwind CSS. Kein SPA, keine öffentliche JSON-API.
- Suche: PostgreSQL-Volltextsuche (Konfiguration `german`) + `pg_trgm` für unscharfe Suche
- PDF: PyMuPDF für Seitenvorschaubilder beim Import sowie für PDF-Prüfung/Textextraktion/
  Bereichsmarkierung/Zusammenführen mehrerer Dateien im Lehrkraft-Editor
- Rate-Limiting: django-axes
- **KEINE KI-Aufrufe zur Laufzeit.** Die App enthält keinen Anthropic-API-Schlüssel und
  keine Abhängigkeit zu einem KI-Dienst.
- Deployment: Docker Compose (`web`, `db`) hinter bestehendem nginx-Reverse-Proxy (Hetzner).
  Gunicorn als App-Server, statische Dateien über WhiteNoise.

## Konventionen
- Code, Bezeichner, Commits: Englisch. UI-Texte und Fachbegriffe: Deutsch.
  Domänenbegriffe ohne gute Übersetzung dürfen deutsch bleiben (z. B. `Klausur`, `Erwartungshorizont`).
- Formatierung/Linting: ruff. Tests: pytest + pytest-django.
- Konfiguration und Geheimnisse ausschließlich über Umgebungsvariablen (`.env`, nie committen;
  `.env.example` pflegen).
- Jede View braucht eine explizite Rechteprüfung. Standard ist „verweigern“.
- Kleine, nachvollziehbare Schritte; nach jeder Phase müssen alle Tests grün sein.
- **Klausur-PDFs und Import-Pakete werden niemals committet** (urheberrechtlich geschützt).
  `.gitignore` entsprechend pflegen; Testdaten nur als selbst erstellte Dummy-PDFs.
- **Farbpalette** (als Tailwind-Theme-Farben in `app/tailwind/input.css` hinterlegt, Klassen
  `bg-brand-dark`/`bg-brand-blue`/`bg-brand-pink`/`bg-brand-bg` usw.): für neue UI-Elemente
  und Anpassungen durchgängig verwenden.
  - Dunkelblau `#010D6E` (`brand-dark`): primäre Aktionen, Kopfzeile/Navigation, aktive
    Zustände.
  - Hellblau `#00B2FE` (`brand-blue`): Links, Fokus-Ringe auf Formularfeldern, dezente
    Hover-Flächen.
  - Pink `#D4004B` (`brand-pink`): Akzent für klickbare Vorschlags-Chips (regelbasierte
    Vorschläge).
  - Hintergrund hell `#F6F3EE` (`brand-bg`) oder Weiß: Seiten- bzw. Kartenhintergrund.
  - Rot bleibt reserviert für destruktive Aktionen, Fehler und die Nachschreibtermin-Warnung
    – wird von der Markenpalette nicht verdrängt. Grün/Amber/sonstige Statusfarben (Erfolg,
    Hinweis) bleiben ebenfalls unverändert semantisch, nicht markenfarbig.
  - CSS-Build: `scripts/tailwindcss.sh -i app/tailwind/input.css -o app/static/css/tailwind.css`
    nach Template-Änderungen neu ausführen (lädt bei Bedarf das Standalone-Binary, kein
    Node/npm nötig).

## Projektstruktur (Ziel)
```
app/                 # Django-Projekt
  config/            # settings, urls, wsgi
  accounts/          # Lehrkräfte, Zugangscodes, Rollen, Login
  archiv/            # Fach, Klausur, Aufgabe, Teilaufgabe, Thema, Sichtbarkeit, Suche
  importer/          # Import-Pakete: Validierung, Vorschau, Import, Protokoll
  adminbereich/      # eigene Admin-Oberfläche
  editor/            # Lehrkraft-Editor: Upload, Zerlegung, Status-Workflow
  templates/, static/
zerlegung/           # Werkzeug für Claude Code, NICHT Teil der Web-App
schema/              # JSON-Schemata (von App UND zerlegung/ genutzt)
docker/, docker-compose.yml, .env.example
```

---

## Rollen
- **SuS**: Login nur per Zugangscode (kein Konto, keine E-Mail). Die Session ist an den Code
  gebunden; wird der Code gesperrt oder läuft er ab, endet die Session beim nächsten Request.
- **Lehrkraft**: persönliches Konto (E-Mail + Passwort). Registrierung → Status „ausstehend“
  → Freischaltung durch Admin.
- **Admin**: Lehrkraft mit Admin-Recht.

## Adminbereich (eigene Oberfläche, nicht das Django-Admin)
- Lehrkräfte freischalten, sperren, Fächer zuordnen, Admin-Recht vergeben, endgültig löschen
  (siehe Abschnitt „Lehrkräfte und Zugangscodes löschen“)
- Zugangscodes verwalten: je Code ein Fach + Bezeichnung (z. B. „Mathe-LK Abi 2027“),
  Ablaufdatum, sperrbar, endgültig löschbar. Der Code wird nur einmal bei Erstellung im
  Klartext angezeigt.
- Fächer anlegen
- Import-Pakete hochladen, prüfen, importieren; Import-Protokoll einsehen
- Zugriffsprotokoll für Nachschreibklausuren einsehen
- Klausuren aus dem Lehrkraft-Editor zur Freigabe prüfen, freigeben oder mit Kommentar ablehnen
  (siehe Abschnitt „Lehrkraft-Editor“)
- Themen, Operatoren und Anforderungsbereich bestehender Teilaufgaben pflegen – bei jeder
  Klausur unabhängig von ihrem Status, inklusive Massenbearbeitung je Fach und
  Änderungsprotokoll (siehe Abschnitt „Themen-Pflege durch Admins“)
- Das Django-Admin bleibt nur für Notfälle/Superuser, unter nicht erratbarem Pfad, nicht verlinkt.

## Fächer & Sichtbarkeit
- `Fach` ist ein eigenes Datenmodell; der Themenbaum hängt am Fach.
- Lehrkräfte sehen nur Klausuren ihrer zugeordneten Fächer.
- SuS sehen nur Klausuren des Fachs, für das ihr Code gilt.
- Erwartungshorizonte sind nur für Lehrkräfte sichtbar.

## Nachschreibklausuren — SICHERHEITSKRITISCH
- Jede Klausur hat das Pflichtfeld `termin` (`haupttermin` | `nachschreibtermin`).
- Sichtbarkeit wird an **EINER** zentralen Stelle geregelt:
  `Klausur.objects.sichtbar_fuer(request)` (bzw. analog für Aufgaben/Teilaufgaben).
  Alle Views, Suche, Downloads, Vorschaubilder und Zählungen nutzen ausschließlich diese Methode.
  Mit dem Lehrkraft-Editor kommt der Freigabe-`status` als zweite Sichtbarkeitsdimension hinzu
  (siehe Abschnitt „Lehrkraft-Editor“); er wird ebenfalls ausschließlich hier geprüft, nicht in
  einzelnen Views. Admins sind dabei standardmäßig **nicht** privilegiert: Entwürfe/eingereichte/
  abgelehnte Klausuren fremder Lehrkräfte dürfen in der allgemeinen Suche, im Themenbrowser und
  in deren Filter-/Trefferzahlen nicht auffindbar sein – nur die erstellende Lehrkraft selbst
  sieht ihre eigenen unfertigen Klausuren dort. Nur `sichtbar_fuer(request, admin_pruefung=True)`
  – explizit genutzt von den Admin-Prüf-/Verwaltungsansichten (Zur Freigabe, Klausuren-
  Verwaltung, Themen-Pflege) sowie der davon verlinkten Datei-/Vorschaubild-Auslieferung –
  zeigt Admins alle Status innerhalb ihrer eigenen Fächer.
- SuS erhalten Nachschreibklausuren **unter keinen Umständen**: nicht in Treffern,
  Trefferanzahlen, Filteroptionen, Vorschaubildern, Downloads oder Fehlermeldungen.
  Ein direkter Aufruf einer Nachschreib-URL liefert für SuS 404 (nicht 403).
- Dateien (PDFs, Vorschaubilder) liegen außerhalb des Webroots; Auslieferung nur über eine
  View mit Rechteprüfung per nginx `X-Accel-Redirect`.
- Lehrkräfte: Nachschreibklausuren standardmäßig ausgeblendet. Einblenden nur per Schalter
  „Nachschreibklausuren anzeigen“, gültig für die laufende Session. Im aktiven Modus:
  dauerhaftes rotes Banner, roter Rahmen und Markierung an jedem betroffenen Treffer.
- Jeder Abruf einer Nachschreibklausur wird protokolliert (Lehrkraft, Zeitpunkt, Klausur).
- **Pflicht-Tests:** Für jede Route, die Klausurdaten ausgibt, existiert ein Test, der sicherstellt,
  dass ein SuS-Login keine Nachschreibklausur sieht. Neue Routen ohne diesen Test sind unfertig.

## Authentifizierung & Sicherheit
- Passwörter und Zugangscodes nur gehasht speichern.
- Rate-Limiting bei Lehrkraft-Login und Code-Eingabe (django-axes).
- Sichere Cookies, `SECURE_PROXY_SSL_HEADER`, HTTPS-only, HSTS. CSRF überall aktiv.
- Keine personenbezogenen Daten von SuS.
- Lehrkräfte können ihr Passwort im persönlichen Bereich selbst ändern (aktuelles
  Passwort erforderlich, Session bleibt dabei gültig). SuS haben kein Konto und damit
  keine Passwort-Verwaltung.

## Lehrkräfte und Zugangscodes löschen
- Zusätzlich zu „Sperren“ gibt es „Endgültig löschen“ für Lehrkraft-Konten. Technisch eine
  **Anonymisierung in der bestehenden Datenbankzeile**, kein `DELETE` der Zeile: E-Mail,
  Vor- und Nachname werden entfernt, das Passwort invalidiert, `status` auf einen neuen,
  endgültigen Wert `geloescht` gesetzt (zusätzlich zu `ausstehend`|`aktiv`|`gesperrt`; keine
  Rückkehr von dort). Nur so bleiben Fremdschlüssel aus Protokollen (`NachschreibZugriff`,
  `Importprotokoll`, `AenderungsProtokoll`) gültig und weiterhin auswertbar, ohne
  personenbezogene Daten zu enthalten; sie zeigen statt der E-Mail „gelöschte Lehrkraft #<id>“.
  Der Status `geloescht` beendet laufende Sessions automatisch über die bestehende
  `LehrkraftSessionMiddleware` (sie prüft bereits „Status ≠ aktiv“), ohne dass diese
  geändert werden muss.
- Bestätigungsdialog: Der Admin tippt die E-Mail-Adresse der Lehrkraft ein. Der Dialog zeigt
  vorher an, was mit den Daten passiert:
  - Freigegebene Klausuren der Lehrkraft bleiben erhalten; `ersteller` bleibt auf das
    anonymisierte Konto verweisen (zeigt also „gelöschte Lehrkraft“ statt einer E-Mail).
  - Für Entwürfe, eingereichte und abgelehnte Klausuren wählt der Admin: an einen Admin
    übertragen (neuer `ersteller`) oder mitlöschen (inkl. Dateien).
- Ein Admin kann sich nicht selbst löschen. Der letzte Admin kann nicht gelöscht werden.
- Zugangscodes können ebenfalls endgültig gelöscht werden (zusätzlich zu „Sperren“). Aktive
  SuS-Sessions mit diesem Code enden beim nächsten Request (dieselbe Prüfung wie bei
  Ablauf/Sperrung, `Zugangscode` existiert dann einfach nicht mehr).
- Jede Löschung (Lehrkraft-Konto, Zugangscode) wird protokolliert (Modell `Loeschprotokoll`):
  welcher Admin, wann, welches Konto – ohne personenbezogene Daten des gelöschten Kontos im
  Protokolleintrag selbst.
- **Pflicht-Tests:** Rechte (nur Admins), Schutz des letzten Admins, Schutz vor Selbstlöschung,
  korrekte Behandlung der Klausuren (freigegeben bleibt/zeigt „gelöschte Lehrkraft“, Entwurf
  wird je nach Wahl übertragen oder mit Dateien gelöscht), Pseudonymisierung aller
  Protokolltypen, Session-Ende nach Code-Löschung.

---

## Datenmodell (Kern)
- **Fach**: Name, Kürzel (z. B. `M`)
- **Thema**: gehört zu Fach, hierarchisch (Eltern-Thema), stabile `kennung`
  (z. B. `analysis.diff.wendepunkt`), Name, Synonymliste, Kursniveau (`alle`|`LK`)
- **Klausur**: Fach, Jahr, Kursart (`GK`|`LK`), Termin,
  Titel, Hilfsmittel (`TR`: Taschenrechner, umfasst WTR/GTR|`CAS`), PDF, Erwartungshorizont-PDF (optional),
  Importprotokoll-Referenz, Status (`entwurf`|`eingereicht`|`freigegeben`|`abgelehnt`,
  siehe Abschnitt „Lehrkraft-Editor“), Ersteller (Lehrkraft, leer bei Admin-Import; bleibt
  nach endgültiger Löschung des Kontos bestehen und zeigt dann „gelöschte Lehrkraft“ –
  siehe Abschnitt „Lehrkräfte und Zugangscodes löschen“), Manuell geändert am/von (siehe
  Abschnitt „Themen-Pflege durch Admins“),
  Ablehnungskommentar (Pflicht bei Status `abgelehnt`)
  Eindeutig: Fach + Jahr + Kursart + Termin + Hilfsmittel (kein `Variante`-Feld mehr, siehe
  Abschnitt „Lehrkraft-Editor“ → Mehrdatei-Upload)
- **PdfTeildatei**: eine einzelne, von der Lehrkraft hochgeladene Ursprungsdatei (Klausur-PDF
  oder Erwartungshorizont), die zu einem Gesamt-PDF zusammengeführt wird: Klausur, Zielfeld
  (`pdf`|`erwartungshorizont`), Reihenfolge, Original-Dateiname, Seitenzahl im Gesamt-PDF (für
  spätere Nachvollziehbarkeit, welche Seiten aus welcher Datei stammen). Siehe Abschnitt
  „Lehrkraft-Editor“ → Mehrdatei-Upload.
- **Aufgabe**: Klausur, Nummer, Seitenbereich, Prüfungsteil (`hilfsmittelfrei`|`mit_hilfsmitteln`),
  Aufgabenbereich (`pflicht`|`wahlpflicht`|`keine_angabe`, für ältere Klausuren ohne diese
  Einteilung). Kein `Kontext`-Feld mehr.
- **Teilaufgabe**: Aufgabe, Bezeichnung (z. B. `2b`), Text, Seite, Punkte (optional),
  Themen (M2M), Anforderungsbereich (I–III), Operatoren, Begründung der Zuordnung
- **Bereich**: gehört zu genau einer Aufgabe oder einer Teilaufgabe, Seite, Koordinaten
  normiert auf 0–1 relativ zur Seitengröße, Flag „zu prüfen“ (gesetzt, wenn sich durch eine
  Umsortierung der PDF-Teildateien die Seiten verschoben haben und die neue Seite nicht
  eindeutig bestimmbar war). Mehrere Bereiche pro Aufgabe/Teilaufgabe möglich, auch über
  mehrere Seiten. Entsteht nur im Lehrkraft-Editor (siehe dort), nicht beim Admin-Import.
- **AenderungsProtokoll**: Admin, Zeitpunkt, Teilaufgabe, Feld (`themen`|`operatoren`|
  `anforderungsbereich`), alter Wert, neuer Wert. Siehe Abschnitt „Adminbereich“ →
  Themen-Pflege.
- Volltext-Suchvektor auf Teilaufgabe (Text + Themennamen + Synonyme)

## Inhalte: Offline-Zerlegung + Import
Zerlegung und Kategorisierung passieren **außerhalb** der App (siehe `zerlegung/README.md`).
Die App importiert nur fertige, geprüfte Daten.

### Import-Paket (ZIP)
```
zerlegung-<fach>-<datum>.zip
├── manifest.json            # Schema-Version, Fach-Kürzel, Erstellungsdatum
├── taxonomie.json           # optional: Themenbaum des Fachs (neu oder aktualisiert)
├── klausuren/
│   └── <klausur-id>.json    # Metadaten, Aufgaben, Teilaufgaben, Themen
└── dateien/
    ├── <klausur-id>.pdf
    └── <klausur-id>-ewh.pdf # Erwartungshorizont (optional)
```

Beispiel `klausuren/<klausur-id>.json` (verkürzt):
```json
{
  "id": "M-2024-LK-HT",
  "fach": "M",
  "jahr": 2024,
  "kursart": "LK",
  "termin": "haupttermin",
  "titel": "Analysis – Prüfungsteil B",
  "hilfsmittel": "TR",
  "aufgaben": [
    {
      "nummer": 1,
      "seiten": [2, 3],
      "pruefungsteil": "mit_hilfsmitteln",
      "aufgabenbereich": "pflicht",
      "teilaufgaben": [
        {
          "bezeichnung": "1c",
          "seite": 3,
          "text": "Ermitteln Sie den Zeitpunkt, zu dem der Bestand am stärksten zunimmt.",
          "punkte": 6,
          "themen": ["analysis.diff.wendepunkt", "analysis.anwendung.wachstum"],
          "anforderungsbereich": "II",
          "operatoren": ["ermitteln"],
          "begruendung": "Stärkste Zunahme = Maximum der 1. Ableitung = Wendestelle."
        }
      ]
    }
  ]
}
```

### Import-Regeln
- Nur Admins dürfen importieren. Dieser Weg bleibt unverändert neben dem Lehrkraft-Editor
  bestehen; importierte Klausuren erhalten direkt Status `freigegeben`.
- Ablauf: Upload → Validierung gegen JSON-Schema (`schema/`) → Vorschau
  (neu / aktualisiert / Fehler je Klausur) → Bestätigung → Import in **einer**
  Datenbanktransaktion (alles oder nichts) → Vorschaubilder erzeugen.
- Erneuter Import mit gleichem eindeutigem Schlüssel aktualisiert die Klausur (inkl. Ersetzen
  ihrer Aufgaben), statt sie zu duplizieren.
- Themen werden über `kennung` referenziert. Unbekannte Kennungen sind ein Fehler,
  sie werden nicht still angelegt.
- `termin` ist Pflicht. Fehlt er oder ist er ungültig, wird die Klausur abgelehnt.
  Im Zweifel nie als Haupttermin behandeln.
- Jeder Import wird protokolliert (wer, wann, Paketname, Ergebnis, Anzahl neu/aktualisiert).
- Zusätzlich Management-Command `import_paket <zip>` für den Erstbestand (gleiche Logik).
- Ältere Pakete, die noch die inzwischen entfernten Felder `variante` (Klausur) oder
  `kontext` (Aufgabe) enthalten, werden weiterhin akzeptiert – die Felder werden gelesen,
  aber ignoriert, und die Vorschau zeigt je betroffener Klausur einen Hinweis
  (kein Fehler, kein Abbruch).
- Wird eine Klausur manuell im Adminbereich geändert (siehe Abschnitt „Themen-Pflege durch
  Admins“) und später erneut per Paket importiert, zeigt die Vorschau eine Warnung
  („manuell geändert am … von …, Import überschreibt das“), bevor die Aktualisierung
  bestätigt wird.

## Ordner `zerlegung/` (Werkzeug für Claude Code, nicht Teil der Web-App)
- `README.md`: Arbeitsanweisung für Claude Code:
  - PDFs aus `zerlegung/eingang/` lesen, Seiten visuell auswerten (Formeln, Graphen, Tabellen)
  - Aufgaben/Teilaufgaben erkennen, Text sinngetreu übernehmen (Formeln als LaTeX)
  - Themen **nur** aus `taxonomien/<fach>.json` wählen; implizite Themen erkennen
  - Anforderungsbereich, Operatoren und kurze Begründung je Teilaufgabe
  - Termin (Haupt/Nachschreib) aus dem Dokument bestimmen; wenn unklar: nachfragen
  - Ergebnis gegen `schema/` validieren und als ZIP in `zerlegung/pakete/` ablegen
  - Prüfungsteil (hilfsmittelfrei / mit Hilfsmitteln), Aufgabenbereich und Hilfsmittel
    aus dem Dokument bestimmen
- `taxonomien/mathematik.json`: Themenbaum Mathematik (Analysis, Analytische Geometrie und
  Lineare Algebra, Stochastik). Ein Entwurf liegt vor; in Phase 4 prüft Claude ihn gegen die
  Kernlehrpläne (2014 und 2023) und die Abitur-Vorgaben in `zerlegung/quellen/`:
  Kursniveau (GK/LK) je Thema korrigieren, fehlende Themen ergänzen, Abweichungen
  als Liste zur Bestätigung vorlegen, nicht still ändern.
- `eingang/`, `pakete/`, `quellen/`: in `.gitignore`
- Validierungsskript `zerlegung/validate.py`, das dieselben Schemata nutzt wie die App

## Suche
- Kombiniert Volltext, Themen (inkl. Unterthemen) und Synonyme.
- Filter: Fach (wenn mehrere), Jahr, Kursart, Thema, Anforderungsbereich, Hilfsmittel und
  Prüfungsteil. Der Filter „nur hilfsmittelfrei“ ist für SuS prominent sichtbar.
  Termin-Filter nur für Lehrkräfte im aktivierten Nachschreibmodus.
- Treffer auf Ebene der Teilaufgabe, gruppiert nach Klausur, mit Link zur passenden PDF-Seite.
- Themenbrowser: Themenbaum durchklicken → alle passenden Teilaufgaben. Die Auswahl steht in
  der URL (`?thema=<kennung>`), damit Neuladen, Teilen des Links und die Zurück-Taste
  funktionieren. Ein Klick auf ein Thema scrollt die Seite nach oben; dort erscheint ein
  Kopfbereich mit Brotkrumenpfad des gewählten Themas (z. B. „Analysis › Differentialrechnung
  › Wendepunkte › Interpretation“), der Trefferzahl und einem Button „Auswahl aufheben“.
  Technisch per HTMX (`hx-push-url`, Scroll an den Seitenanfang nach dem Swap). Im Baum ist das
  aktive Thema hervorgehoben, seine Vorfahren sind aufgeklappt. Für die Trefferzahl gelten
  dieselben Sichtbarkeitsregeln wie überall (`sichtbar_fuer`): keine Nachschreib- oder
  nicht freigegebenen Klausuren für SuS mitgezählt.

## Lehrkraft-Editor
Zusätzlich zum Admin-Import (siehe oben) können Lehrkräfte Klausuren selbst hochladen und in
einem geführten Editor zerlegen. Weiterhin gilt uneingeschränkt: **keine KI-Aufrufe zur
Laufzeit.** Unterstützung erfolgt nur durch regelbasierte Vorschläge und optional durch JSON,
das die Lehrkraft mit einem eigenen, externen KI-Werkzeug erzeugt (Option C unten) – die App
selbst ruft dabei nichts auf.

### Status-Workflow (Freigabe durch Admin)
- `status`: `entwurf` → `eingereicht` → `freigegeben`, oder `eingereicht` → `abgelehnt`
  (mit Pflichtkommentar des Admins) → zurück in Bearbeitung durch die Lehrkraft.
- Nur `freigegeben` ist für SuS und andere Lehrkräfte sichtbar. Entwürfe, eingereichte und
  abgelehnte Klausuren sehen nur die erstellende Lehrkraft und Admins.
- Der Status wird ausschließlich in `sichtbar_fuer` berücksichtigt (siehe Abschnitt
  „Nachschreibklausuren“), nie in einzelnen Views.
- Migration: bereits vorhandene Klausuren erhalten `freigegeben`. Admin-Importe setzen
  weiterhin direkt `freigegeben`.
- Freigegebene Klausuren dürfen nur noch Admins bearbeiten.
- Adminbereich: Liste „Zur Freigabe“, Detailansicht mit PDF, eingezeichneten Bereichen und
  allen Daten; der Termin (Haupt-/Nachschreibtermin) ist dort deutlich hervorgehoben, damit
  eine falsche Angabe vor der Freigabe auffällt. Aktionen: Freigeben / Ablehnen mit Kommentar.
- Lehrkräfte sehen unter „Meine Klausuren“ den Status und ggf. den Ablehnungskommentar.

### Editor (Assistent in 4 Schritten, Zwischenstand wird automatisch gespeichert)
1. **Metadaten**: Fach (nur zugeordnete Fächer), Jahr, Kursart GK/LK, Hilfsmittel, Titel.
   Termin ist Pflicht und hat **keinen** Standardwert. Existiert der eindeutige Schlüssel
   (Fach + Jahr + Kursart + Termin + Hilfsmittel) bereits, wird gewarnt.
2. **PDF & Aufgaben**: Upload des Klausur-PDFs, optional als mehrere Dateien (siehe
   „Mehrdatei-Upload“ unten), optional Erwartungshorizont. Seiten werden angezeigt; die
   Lehrkraft legt Aufgaben an (Nummer, Prüfungsteil, Aufgabenbereich) und markiert deren
   Bereiche per Rechteck auf den Seiten.
3. **Teilaufgaben**: Je Teilaufgabe Bereich(e) per Rechteck markieren. Der Text wird aus dem
   markierten Bereich vorbefüllt und ist bearbeitbar. Dazu Punkte, Operatoren,
   Anforderungsbereich und Themen, jeweils mit Vorschlägen (siehe unten).
4. **Prüfen & Einreichen**: Zusammenfassung mit Hinweisen auf Lücken (z. B. Teilaufgabe ohne
   Thema, Aufgabe ohne Bereich, Bereich mit Flag „zu prüfen“). Einreichen nur, wenn
   Pflichtangaben vollständig sind.

### Mehrdatei-Upload
- In Schritt 2 können mehrere PDF-Dateien hochgeladen werden, z. B. eine Datei je Aufgabe –
  ebenso mehrere Dateien für den Erwartungshorizont. Die Lehrkraft legt die Reihenfolge per
  Drag & Drop fest, alternativ über Pfeil-Buttons (ohne Maus bedienbar).
- Die Dateien werden serverseitig mit PyMuPDF zu **einem** PDF je Zielfeld (Klausur-PDF,
  Erwartungshorizont) zusammengeführt (`insert_pdf`). Alle Seitenangaben und Bereiche
  beziehen sich ausschließlich auf dieses Gesamt-PDF, nie auf die Einzeldateien.
- Jede Einzeldatei durchläuft dieselbe Upload-Prüfung wie bisher (siehe „Sicherheit“ unten).
  Größen- und Seitenlimit gelten für das zusammengeführte Gesamt-PDF.
- Solange die Klausur im Entwurf ist, können Dateien ergänzt, entfernt oder umsortiert werden.
  Verschiebt das bereits gezeichnete Bereiche auf andere Seiten, werden ihre Seitenangaben
  automatisch mitverschoben; ist das nicht eindeutig möglich (z. B. eine entfernte Datei
  enthielt bereits markierte Bereiche), wird der betroffene Bereich mit dem Flag „zu prüfen“
  markiert statt still gelöscht oder falsch zugeordnet – sichtbar als Lücke in Schritt 4.
- Die Original-Dateinamen werden mitgespeichert (Feld an `PdfTeildatei`), damit
  nachvollziehbar bleibt, welche Seiten aus welcher Datei stammen.

### Bereichsmarkierung
- PDF-Anzeige im Browser mit PDF.js, lokal ausgeliefert (kein CDN). Das PDF kommt über die
  bestehende geschützte Auslieferungs-View.
- Rechtecke ziehen, verschieben, in der Größe ändern und löschen. Eine Aufgabe/Teilaufgabe kann
  mehrere Bereiche haben, auch über mehrere Seiten (Modell `Bereich`, siehe „Datenmodell“).
- Textextraktion serverseitig mit PyMuPDF (`get_text(clip=...)`). Bei Seiten ohne Textebene
  vorher OCRmyPDF (lokal auf dem Server).
- JavaScript so schlank wie möglich: Vanilla JS oder Alpine.js, kein Build-Framework. Die
  Kommunikation mit dem Server läuft über HTMX bzw. normale Formular-Posts mit CSRF.
- Optional, wenn wenig Aufwand: in Suchtreffern einen Bildausschnitt der Teilaufgabe zeigen.

### Regelbasierte Vorschläge (eigenes Modul, reine Funktionen, gut getestet)
- **Teilaufgaben:** Muster wie „a)“, „1.2“, „(6 Punkte)“ erkennen und eine Aufteilung vorschlagen.
- **Operatoren:** Abgleich mit einer Operatorenliste je Fach (z. B.
  `schema/operatoren/mathematik.json` mit Operator → typischer Anforderungsbereich; liegt
  unter `schema/`, nicht unter `zerlegung/`, da die Liste zur Laufzeit von der App selbst
  gelesen wird – analog zu den JSON-Schemata, die ebenfalls von App und `zerlegung/`
  gemeinsam genutzt werden). Daraus den Anforderungsbereich vorschlagen.
- **Themen:** Abgleich des Textes mit Themennamen und Synonymen der Taxonomie
  (Kleinschreibung, Umlaute normalisieren, einfache Wortstamm-Toleranz). Treffer nach
  Relevanz sortieren.
- Vorschläge werden als anklickbare Chips angezeigt und **nie** ungefragt übernommen.
- Zusätzlich manuelle Themenauswahl: Baumansicht + Suchfeld über Namen und Synonyme.

### Option C: JSON aus eigenem KI-Werkzeug
- In Schritt 3 Button „Prompt für eigenes KI-Werkzeug erzeugen“. Der erzeugte Prompt enthält:
  die Metadaten aus Schritt 1, die Taxonomie des Fachs (Kennung, Name, Synonyme), das exakte
  erwartete JSON-Format mit einem vollständigen Beispiel und die Anweisung, ausschließlich
  gültiges JSON auszugeben. Mit Kopier-Button und Download als `.txt`.
- Feld „JSON einfügen“. Validierung mit **demselben** Schema wie der Import (nur der
  Aufgabenteil). Die Metadaten aus Schritt 1 haben Vorrang; Abweichungen im JSON, insbesondere
  beim Termin, werden angezeigt und müssen bestätigt werden.
- Fehlermeldungen auf Deutsch mit genauem Pfad, z. B. „Aufgabe 2, Teilaufgabe b: Thema
  `analysis.diff.wendepunkt.xyz` existiert nicht“.
- Die UI muss klar zeigen, welches Format erwartet wird: Kurzbeschreibung direkt am Feld,
  aufklappbares Beispiel-JSON und ein Link zur vollständigen Formatbeschreibung.
- Das JSON enthält keine Koordinaten, sondern nur Seitenzahlen. Fehlende Bereiche werden in
  Schritt 4 als Lücke angezeigt und von der Lehrkraft nachgezeichnet.
- Hinweis in der UI: Die App sendet nichts an KI-Dienste. Die Lehrkraft entscheidet selbst, ob
  sie das PDF in ein eigenes Werkzeug lädt.

### Sicherheit (zusätzlich zu „Authentifizierung & Sicherheit“)
- Upload nur für Lehrkräfte und nur in zugeordneten Fächern.
- Nur PDF: Prüfung von Dateiendung, MIME-Typ und Magic Bytes sowie Öffnen-Test mit PyMuPDF.
  Größenlimit (z. B. 30 MB) und Seitenlimit konfigurierbar über Umgebungsvariablen.
- Speicherung außerhalb des Webroots unter zufälligem Dateinamen.
- **Pflicht-Tests** (zusätzlich zu den bestehenden Nachschreib-Tests):
  - SuS sehen niemals Klausuren mit Status ≠ `freigegeben` (Suche, Detail, Download,
    Vorschaubilder, Zählungen).
  - Lehrkraft B sieht keine Entwürfe von Lehrkraft A.
  - Lehrkräfte können Klausuren nur in ihren zugeordneten Fächern hochladen/bearbeiten, und
    nach Freigabe nicht mehr selbst bearbeiten.

## Themen-Pflege durch Admins
- Admins können bei **jeder** Klausur – auch freigegebenen und per Admin-Import
  entstandenen – je Teilaufgabe Themen, Operatoren und Anforderungsbereich ändern. Text,
  Punkte, Seite und Bereiche bleiben dabei unangetastet: Es geht um Nachkategorisierung,
  nicht um inhaltliche Änderungen.
- Dafür werden die Vorschlags-Bausteine aus Editor-Schritt 3 wiederverwendet (regelbasierte
  Vorschläge, Themenbaum mit Suche), eingebettet in eine schlanke Admin-Ansicht: eine Liste
  der Teilaufgaben (Text nur zur Orientierung, nicht editierbar) mit den änderbaren Feldern
  Themen/Operatoren/Anforderungsbereich. **Keine** PDF-Anzeige/Bereichsmarkierung hier – die
  ist nur im Lehrkraft-Editor nötig, wo auch Bereiche selbst entstehen. Die Klausur bleibt
  während der Bearbeitung normal sichtbar; Änderungen wirken sofort beim Speichern.
- Jede Änderung wird protokolliert: Admin, Zeitpunkt, Teilaufgabe, Feld, alter → neuer Wert
  (Modell `AenderungsProtokoll`, siehe „Datenmodell“). Im Adminbereich einsehbar.
- Massenbearbeitung je Fach: „Thema X bei allen Teilaufgaben des Fachs durch Thema Y
  ersetzen“ bzw. „Thema X zusätzlich vergeben“, mit Vorschau der betroffenen Teilaufgaben
  vor dem Ausführen. Wird ebenso protokolliert (ein Protokolleintrag je geänderter
  Teilaufgabe, nicht nur ein Sammeleintrag).
- Siehe Abschnitt „Import-Regeln“ für die Warnung beim erneuten Paket-Import einer manuell
  geänderten Klausur.

## Nicht-Ziele (vorerst)
- Keine KI-Aufrufe zur Laufzeit der App – auch Option C im Lehrkraft-Editor ruft kein
  KI-Modell von der App aus auf, sondern erzeugt nur einen Prompt für ein externes,
  eigenes Werkzeug der Lehrkraft.
- Keine personalisierten SuS-Konten, keine Lösungsabgabe
- Keine öffentliche API, keine Native-App

---

## Phasen
1. Projektgerüst, Docker Compose (dev), Rollen, Login (Lehrkraft + Code), Adminbereich
   (Lehrkräfte, Fächer, Codes)
2. Datenmodell + zentrale Sichtbarkeitslogik inkl. Pflicht-Tests für Nachschreibklausuren
3. JSON-Schemata + Import (Validierung, Vorschau, Transaktion, Protokoll, Management-Command)
4. `zerlegung/`: README, Mathematik-Taxonomie prüfen (gegen Lehrpläne in `quellen/`),
   Validierungsskript; erster Testimport mit 2–3 echten Klausuren
5. Suche, Themenbrowser, Klausuransicht, Nachschreibmodus für Lehrkräfte
6. Produktions-Deployment auf Hetzner (Compose prod, nginx-Snippet mit `X-Accel-Redirect`, Backups)
7. Lehrkraft-Editor (siehe Abschnitt „Lehrkraft-Editor“), in Teilphasen E1–E5:
   - E1: Status-Workflow (Datenmodell, zentrale Sichtbarkeit, Admin-Freigabeliste,
     „Meine Klausuren“, Pflicht-Tests)
   - E2: Upload + Editor-Grundgerüst (Schritt 1, PDF-Sicherheitsprüfungen, Autosave)
   - E3: PDF-Anzeige & Bereichsmarkierung (PDF.js, Modell `Bereich`, Schritt 2, Textextraktion)
   - E4: Teilaufgaben-Schritt & regelbasierte Vorschläge (Schritt 3, Operatoren, Themen-Abgleich)
   - E5: Prüfen & Einreichen, Option C (Schritt 4, Prompt-Generator, JSON-Einfügen & -Validierung)
8. Erweiterungen, in Teilphasen F1–F5:
   - F1: Felder „Variante“ (Klausur) und „Kontext“ (Aufgabe) entfernen – Modelle, Migration
     mit Kollisionsprüfung, Editor, Suche, JSON-Schemata, Import, `zerlegung/`, Option C
   - F2: Mehrdatei-Upload (siehe Abschnitt „Mehrdatei-Upload“) – Zusammenführen per PyMuPDF,
     Umsortieren, Seiten-/Bereichsanpassung inkl. Flag „zu prüfen“
   - F3: Themen-Pflege durch Admins (siehe Abschnitt „Themen-Pflege durch Admins“) –
     Wiederverwendung der Editor-Schritt-3-Komponente, Änderungsprotokoll, Massenbearbeitung
   - F4: Lehrkräfte und Zugangscodes endgültig löschen (siehe gleichnamigen Abschnitt) –
     Anonymisierung, Bestätigungsdialog, Schutz des letzten Admins
   - F5: Themenansicht (siehe Abschnitt „Suche“) – Brotkrumenpfad, URL-Parameter, Scroll,
     hervorgehobener/aufgeklappter Baum

Arbeite immer nur an der aktuellen Phase (bzw. Teilphase). Vor Beginn einer Phase kurz den
Plan nennen und Rückfragen stellen, wenn Anforderungen unklar sind.