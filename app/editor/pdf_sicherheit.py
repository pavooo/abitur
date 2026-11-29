"""Sicherheitsprüfung für PDF-Uploads im Lehrkraft-Editor (CLAUDE.md, Abschnitt
Lehrkraft-Editor → Sicherheit). Reine Funktionen, unabhängig von Django-Forms, damit sie
ohne Request/Formular-Plumbing testbar sind.

Beim Mehrdatei-Upload (CLAUDE.md, Abschnitt Mehrdatei-Upload) durchläuft jede Einzeldatei
nur die Format-Prüfung (`pruefe_pdf_format`); Größen- und Seitenlimit gelten erst für das
aus allen Teildateien zusammengeführte Gesamt-PDF (`pruefe_limit`).
"""

import pymupdf
from django.conf import settings

ERLAUBTE_ENDUNG = ".pdf"
ERLAUBTE_MIME_TYPEN = {"application/pdf", "application/x-pdf"}
PDF_MAGIC_BYTES = b"%PDF-"


class PdfPruefungFehler(Exception):
    """Die Datei hat eine der Prüfungen nicht bestanden; die Meldung ist auf Deutsch
    und für die Anzeige im Formular gedacht."""


def pruefe_pdf_format(datei) -> int:
    """Prüft Dateiendung, MIME-Typ, Magic Bytes und Öffnen mit PyMuPDF – ohne Größen-
    oder Seitenlimit, das gilt beim Mehrdatei-Upload erst für das Gesamt-PDF. Gibt bei
    Erfolg die Seitenzahl dieser Einzeldatei zurück, sonst `PdfPruefungFehler`."""
    name = datei.name or ""
    if not name.lower().endswith(ERLAUBTE_ENDUNG):
        raise PdfPruefungFehler("Die Datei muss die Endung „.pdf“ haben.")

    if datei.content_type not in ERLAUBTE_MIME_TYPEN:
        raise PdfPruefungFehler("Die Datei muss vom Typ PDF sein.")

    datei.seek(0)
    inhalt = datei.read()
    datei.seek(0)

    if not inhalt.startswith(PDF_MAGIC_BYTES):
        raise PdfPruefungFehler("Die Datei ist keine gültige PDF-Datei.")

    try:
        dokument = pymupdf.open(stream=inhalt, filetype="pdf")
    except Exception as exc:
        raise PdfPruefungFehler("Die PDF-Datei konnte nicht geöffnet werden.") from exc

    try:
        return dokument.page_count
    finally:
        dokument.close()


def pruefe_limit(seitenzahl: int, groesse_bytes: int) -> None:
    """Größen- und Seitenlimit, konfigurierbar über Umgebungsvariablen. Beim
    Mehrdatei-Upload wird dies gegen das zusammengeführte Gesamt-PDF geprüft, nicht
    gegen jede Einzeldatei."""
    max_bytes = settings.KLAUSUR_PDF_MAX_MB * 1024 * 1024
    if groesse_bytes > max_bytes:
        raise PdfPruefungFehler(
            f"Die Datei darf höchstens {settings.KLAUSUR_PDF_MAX_MB} MB groß sein."
        )

    if seitenzahl > settings.KLAUSUR_PDF_MAX_SEITEN:
        raise PdfPruefungFehler(
            f"Die PDF-Datei darf höchstens {settings.KLAUSUR_PDF_MAX_SEITEN} Seiten haben."
        )


def pruefe_pdf(datei) -> int:
    """Format- und Limitprüfung für eine einzelne Datei in einem Schritt (Format
    gegen die Datei selbst, Limit gegen ihre eigene Größe/Seitenzahl) – für den
    einfachen Fall ohne Mehrdatei-Zusammenführung."""
    seitenzahl = pruefe_pdf_format(datei)
    pruefe_limit(seitenzahl, datei.size)
    return seitenzahl
