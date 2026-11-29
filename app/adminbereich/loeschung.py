"""Endgültiges Löschen von Lehrkraft-Konten und Zugangscodes (CLAUDE.md, Abschnitt
Lehrkräfte und Zugangscodes löschen). Lehrkraft-Konten werden nie per `DELETE` entfernt,
sondern in der bestehenden Zeile anonymisiert (`Lehrkraft.endgueltig_loeschen()`) – nur
so bleiben Fremdschlüssel aus Protokollen gültig. Zugangscodes enthalten keine
personenbezogenen Daten und werden deshalb tatsächlich gelöscht.
"""

from accounts.models import Lehrkraft, Loeschprotokoll
from archiv.models import Klausur
from django.db import transaction

UNFERTIGE_STATUS = (Klausur.Status.ENTWURF, Klausur.Status.EINGEREICHT, Klausur.Status.ABGELEHNT)


def ist_letzter_admin(lehrkraft) -> bool:
    if not lehrkraft.ist_admin:
        return False
    andere_admins = (
        Lehrkraft.objects.filter(ist_admin=True)
        .exclude(pk=lehrkraft.pk)
        .exclude(status=Lehrkraft.Status.GELOESCHT)
    )
    return not andere_admins.exists()


def _klausur_mit_dateien_loeschen(klausur) -> None:
    klausur.pdf.delete(save=False)
    klausur.erwartungshorizont_pdf.delete(save=False)
    for teildatei in klausur.pdf_teildateien.all():
        teildatei.datei.delete(save=False)
    klausur.delete()


class LehrkraftLoeschenFehler(Exception):
    """Eine der serverseitigen Schutzbedingungen (Selbstlöschung, letzter Admin) greift."""


@transaction.atomic
def lehrkraft_endgueltig_loeschen(
    *, admin, lehrkraft, unfertige_aktion: str | None, neuer_ersteller=None
) -> None:
    """Löscht eine Lehrkraft endgültig (CLAUDE.md, Abschnitt Lehrkräfte und Zugangscodes
    löschen). `unfertige_aktion` ist `"uebertragen"` oder `"mitloeschen"` und wird nur
    ausgewertet, wenn die Lehrkraft Entwürfe/eingereichte/abgelehnte Klausuren hat –
    freigegebene Klausuren bleiben in jedem Fall erhalten, `ersteller` zeigt danach auf
    das anonymisierte Konto."""
    if lehrkraft.pk == admin.pk:
        raise LehrkraftLoeschenFehler("Ein Admin kann sich nicht selbst löschen.")
    if ist_letzter_admin(lehrkraft):
        raise LehrkraftLoeschenFehler("Der letzte Admin kann nicht gelöscht werden.")

    unfertige = Klausur.objects.filter(ersteller=lehrkraft, status__in=UNFERTIGE_STATUS)
    if unfertige.exists():
        if unfertige_aktion == "uebertragen":
            unfertige.update(ersteller=neuer_ersteller)
        elif unfertige_aktion == "mitloeschen":
            for klausur in list(unfertige):
                _klausur_mit_dateien_loeschen(klausur)
        else:
            raise LehrkraftLoeschenFehler(
                "Für Entwürfe/eingereichte/abgelehnte Klausuren muss eine Aktion gewählt werden."
            )

    beschreibung = f"Lehrkraft #{lehrkraft.pk}"
    lehrkraft.endgueltig_loeschen()
    Loeschprotokoll.objects.create(
        admin=admin, art=Loeschprotokoll.Art.LEHRKRAFT, beschreibung=beschreibung
    )


def zugangscode_endgueltig_loeschen(*, admin, zugangscode) -> None:
    beschreibung = f"Zugangscode „{zugangscode.bezeichnung}“ ({zugangscode.fach.kuerzel})"
    zugangscode.delete()
    Loeschprotokoll.objects.create(
        admin=admin, art=Loeschprotokoll.Art.ZUGANGSCODE, beschreibung=beschreibung
    )
