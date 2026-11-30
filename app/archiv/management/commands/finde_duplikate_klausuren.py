"""Rein lesendes Diagnose-Kommando (siehe Vorfall: in Suche/Themenbrowser erscheinen
Teilaufgaben doppelt). Da `Klausur` einen DB-Unique-Constraint auf
(fach, jahr, kursart, termin, hilfsmittel) trägt (siehe `archiv/models.py`,
"eindeutige_klausur"), dürfen zwei Klausuren mit identischen Werten in allen fünf
Feldern eigentlich nicht existieren – taucht trotzdem eine Teilaufgabe doppelt mit
unterschiedlichem Inhalt auf, hilft dieses Kommando zu sehen, woran es tatsächlich
liegt: an echten Duplikaten (Constraint fehlt/inaktiv), an einer unsichtbaren
Abweichung in einem der Schlüsselfelder (z. B. Groß-/Kleinschreibung, Leerzeichen),
oder daran, dass mehrere Aufgaben/Teilaufgaben unter EINER Klausur hängen geblieben
sind, statt beim letzten Import ersetzt zu werden."""

from collections import defaultdict

from django.core.management.base import BaseCommand

from archiv.models import Klausur


class Command(BaseCommand):
    help = "Listet Klausuren, die denselben eindeutigen Schlüssel teilen (sollte leer sein)."

    def handle(self, *args, **options):
        klausuren = list(
            Klausur.objects.select_related("fach")
            .prefetch_related("aufgaben__teilaufgaben")
            .order_by("fach__kuerzel", "jahr", "kursart", "termin", "hilfsmittel", "pk")
        )

        gruppen = defaultdict(list)
        for klausur in klausuren:
            schluessel = (
                klausur.fach_id,
                klausur.jahr,
                klausur.kursart,
                klausur.termin,
                klausur.hilfsmittel,
            )
            gruppen[schluessel].append(klausur)

        kollisionen = {schluessel: liste for schluessel, liste in gruppen.items() if len(liste) > 1}

        self.stdout.write(f"Klausuren insgesamt: {len(klausuren)}")
        self.stdout.write(f"Davon mit kollidierendem Schlüssel: {len(kollisionen)} Gruppe(n)\n")

        for (fach_id, jahr, kursart, termin, hilfsmittel), liste in kollisionen.items():
            fach = liste[0].fach
            self.stdout.write(
                self.style.WARNING(
                    f"=== Fach {fach.kuerzel!r} (id={fach_id}), Jahr {jahr}, {kursart}, "
                    f"{termin}, Hilfsmittel {hilfsmittel!r} ==="
                )
            )
            for klausur in liste:
                anzahl_aufgaben = klausur.aufgaben.count()
                anzahl_teilaufgaben = sum(a.teilaufgaben.count() for a in klausur.aufgaben.all())
                self.stdout.write(
                    f"  Klausur #{klausur.pk} | Status: {klausur.status} | "
                    f"Titel: {klausur.titel!r} | erstellt: {klausur.pk} | "
                    f"Aufgaben: {anzahl_aufgaben}, Teilaufgaben: {anzahl_teilaufgaben} | "
                    f"Importprotokoll: {klausur.importprotokoll_id}"
                )

        if not kollisionen:
            self.stdout.write(
                self.style.SUCCESS(
                    "Keine kollidierenden Klausur-Schlüssel gefunden – das Problem liegt "
                    "dann vermutlich an mehrfachen Aufgaben/Teilaufgaben innerhalb EINER "
                    "einzelnen Klausur. Bitte zusätzlich "
                    "'python manage.py finde_doppelte_teilaufgaben' ausführen."
                )
            )
