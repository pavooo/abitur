"""Zentrale Sichtbarkeitslogik für Klausuren (siehe CLAUDE.md, Abschnitt
Nachschreibklausuren – SICHERHEITSKRITISCH).

Dieses Modul kennt absichtlich keine Modelle aus `archiv.models`, damit
`Klausur` (und alle anderen Modelle) es gefahrlos importieren können.
"""

import dataclasses

from django.db import models

# Session-Schlüssel für den Lehrkraft-Schalter "Nachschreibklausuren anzeigen"
# (Umschalter/Banner folgen erst mit der Klausuransicht in Phase 5).
NACHSCHREIBMODUS_SESSION_KEY = "nachschreibmodus_aktiv"


class Termin(models.TextChoices):
    HAUPTTERMIN = "haupttermin", "Haupttermin"
    NACHSCHREIBTERMIN = "nachschreibtermin", "Nachschreibtermin"


class Status(models.TextChoices):
    """Freigabe-Status einer Klausur aus dem Lehrkraft-Editor (siehe CLAUDE.md,
    Abschnitt Lehrkraft-Editor). Admin-Importe setzen immer FREIGEGEBEN."""

    ENTWURF = "entwurf", "Entwurf"
    EINGEREICHT = "eingereicht", "Eingereicht"
    FREIGEGEBEN = "freigegeben", "Freigegeben"
    ABGELEHNT = "abgelehnt", "Abgelehnt"


@dataclasses.dataclass(frozen=True)
class Sichtbarkeitskontext:
    fach_ids: list
    erlaubte_termine: list
    status_filter: models.Q


def sichtbarkeitskontext_fuer(request, *, admin_pruefung: bool = False) -> Sichtbarkeitskontext:
    """Leitet aus dem Request ab, welche Fächer/Termine/Status sichtbar sein dürfen.

    SuS: nur das Fach ihres Zugangscodes, ausschließlich Haupttermin, ausschließlich
    freigegebene Klausuren.
    Lehrkraft: nur zugeordnete Fächer; Nachschreibtermin nur bei aktivem
    Nachschreibmodus (Session-Flag); freigegebene Klausuren plus eigene Entwürfe/
    eingereichte/abgelehnte Klausuren (eigene = `ersteller`). Admin-Lehrkräfte sind bei
    Fach und Termin bewusst nicht privilegiert – sie sehen wie jede Lehrkraft nur ihre
    Fächer. Beim Status sind Admins standardmäßig ebenfalls NICHT privilegiert: sonst
    wären fremde Entwürfe/eingereichte/abgelehnte Klausuren in der allgemeinen Suche,
    im Themenbrowser und in der Jahres-/Trefferzahl-Filterliste für jeden Admin
    auffindbar, nicht nur für die erstellende Lehrkraft. Nur wer explizit
    `admin_pruefung=True` übergibt – die Admin-Prüf-/Verwaltungsansichten (Zur
    Freigabe, Klausuren-Verwaltung, Themen-Pflege) sowie die davon verlinkte Datei-/
    Vorschaubild-Auslieferung, die eingereichte Klausuren fremder Lehrkräfte vor der
    Freigabe anzeigen/ausliefern müssen – sieht als Admin alle Status innerhalb der
    eigenen Fächer (siehe Abschnitt Lehrkraft-Editor).
    Alles andere (anonym, keine gültige Session): nichts (Standard: verweigern).
    """
    sus_zugangscode = getattr(request, "sus_zugangscode", None)
    if sus_zugangscode is not None:
        return Sichtbarkeitskontext(
            fach_ids=[sus_zugangscode.fach_id],
            erlaubte_termine=[Termin.HAUPTTERMIN],
            status_filter=models.Q(status=Status.FREIGEGEBEN),
        )

    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        fach_ids = list(user.faecher.values_list("id", flat=True))
        if request.session.get(NACHSCHREIBMODUS_SESSION_KEY, False):
            erlaubte_termine = [Termin.HAUPTTERMIN, Termin.NACHSCHREIBTERMIN]
        else:
            erlaubte_termine = [Termin.HAUPTTERMIN]

        if user.ist_admin and admin_pruefung:
            status_filter = models.Q()
        else:
            status_filter = models.Q(status=Status.FREIGEGEBEN) | models.Q(ersteller=user)

        return Sichtbarkeitskontext(
            fach_ids=fach_ids, erlaubte_termine=erlaubte_termine, status_filter=status_filter
        )

    return Sichtbarkeitskontext(fach_ids=[], erlaubte_termine=[], status_filter=models.Q())
