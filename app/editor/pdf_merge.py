"""Zusammenführen mehrerer PDF-Teildateien zu einem Gesamt-PDF (CLAUDE.md, Abschnitt
Mehrdatei-Upload). Alle Seitenangaben und Bereiche im Editor beziehen sich ausschließlich
auf dieses Gesamt-PDF, nie auf die Einzeldateien.
"""

import pymupdf


def fuege_zusammen(dateien_bytes: list[bytes]) -> bytes:
    """Fügt die übergebenen PDF-Inhalte in der gegebenen Reihenfolge zu einem
    Gesamt-PDF zusammen."""
    ziel = pymupdf.open()
    try:
        for inhalt in dateien_bytes:
            teil = pymupdf.open(stream=inhalt, filetype="pdf")
            try:
                ziel.insert_pdf(teil)
            finally:
                teil.close()
        return ziel.tobytes()
    finally:
        ziel.close()
