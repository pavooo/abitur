"""Rein lesendes Diagnose-Kommando (siehe Vorfall: Teilaufgaben erscheinen doppelt in
Suche/Themenbrowser, obwohl `finde_duplikate_klausuren` keine kollidierenden
Klausur-Schlüssel findet). Prüft die beiden darunterliegenden DB-Unique-Constraints
("eindeutige_aufgabennummer" auf Klausur+Nummer, "eindeutige_teilaufgabe" auf
Aufgabe+Bezeichnung, siehe `archiv/models.py`) direkt gegen den tatsächlichen
Datenbankinhalt – findet es trotzdem Duplikate, sind diese Constraints in der
laufenden Datenbank nicht (mehr) aktiv, am wahrscheinlichsten durch eine nicht
angewendete Migration."""

from collections import defaultdict

from django.core.management.base import BaseCommand

from archiv.models import Aufgabe, Teilaufgabe


class Command(BaseCommand):
    help = "Listet Aufgaben/Teilaufgaben, die denselben eindeutigen Schlüssel teilen."

    def handle(self, *args, **options):
        aufgaben_gruppen = defaultdict(list)
        for aufgabe in Aufgabe.objects.select_related("klausur__fach").all():
            aufgaben_gruppen[(aufgabe.klausur_id, aufgabe.nummer)].append(aufgabe)

        aufgaben_kollisionen = {k: v for k, v in aufgaben_gruppen.items() if len(v) > 1}

        teilaufgaben_gruppen = defaultdict(list)
        for teilaufgabe in Teilaufgabe.objects.select_related("aufgabe__klausur__fach").all():
            teilaufgaben_gruppen[(teilaufgabe.aufgabe_id, teilaufgabe.bezeichnung)].append(
                teilaufgabe
            )

        teilaufgaben_kollisionen = {k: v for k, v in teilaufgaben_gruppen.items() if len(v) > 1}

        self.stdout.write(
            f"Aufgaben mit kollidierender Nummer (gleiche Klausur): "
            f"{len(aufgaben_kollisionen)} Gruppe(n)"
        )
        for (klausur_id, nummer), liste in aufgaben_kollisionen.items():
            klausur = liste[0].klausur
            self.stdout.write(
                self.style.WARNING(
                    f"  Klausur #{klausur_id} ({klausur.fach.kuerzel} {klausur.jahr} "
                    f"{klausur.kursart}, {klausur.titel!r}), Aufgabe Nr. {nummer}: "
                    + ", ".join(f"#{a.pk} (Seiten {a.seite_von}-{a.seite_bis})" for a in liste)
                )
            )

        self.stdout.write(
            f"\nTeilaufgaben mit kollidierender Bezeichnung (gleiche Aufgabe): "
            f"{len(teilaufgaben_kollisionen)} Gruppe(n)"
        )
        for (aufgabe_id, bezeichnung), liste in teilaufgaben_kollisionen.items():
            aufgabe = liste[0].aufgabe
            klausur = aufgabe.klausur
            self.stdout.write(
                self.style.WARNING(
                    f"  Klausur #{klausur.pk} ({klausur.fach.kuerzel} {klausur.jahr} "
                    f"{klausur.kursart}, {klausur.titel!r}), Aufgabe #{aufgabe_id} "
                    f"(Nr. {aufgabe.nummer}), Teilaufgabe {bezeichnung!r}: "
                    + ", ".join(
                        f"#{t.pk} (Themen: {[th.kennung for th in t.themen.all()]})" for t in liste
                    )
                )
            )

        if not aufgaben_kollisionen and not teilaufgaben_kollisionen:
            self.stdout.write(
                self.style.SUCCESS("Keine Duplikate auf Aufgaben-/Teilaufgaben-Ebene gefunden.")
            )
