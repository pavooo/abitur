"""Rein lesendes Diagnose-Kommando: zeigt zu einer Teilaufgaben-Bezeichnung (z. B.
"1(2)") alle passenden Teilaufgaben samt Klausur-Schlüsselfeldern an – gedacht, um
scheinbare Dubletten in Suche/Themenbrowser zu klären (siehe Vorfall), ohne dafür
mehrzeiligen Code über die Shell einfügen zu müssen (das scheitert in manchen
Terminals an automatischer Einrückung beim Einfügen)."""

from django.core.management.base import BaseCommand

from archiv.models import Teilaufgabe


class Command(BaseCommand):
    help = "Zeigt alle Teilaufgaben mit der angegebenen Bezeichnung (optional gefiltert)."

    def add_arguments(self, parser):
        parser.add_argument("--bezeichnung", required=True)
        parser.add_argument("--jahr", type=int, default=None)
        parser.add_argument("--kursart", default=None, help="GK oder LK")

    def handle(self, *args, **options):
        qs = Teilaufgabe.objects.filter(bezeichnung=options["bezeichnung"]).select_related(
            "aufgabe__klausur__fach"
        )
        if options["jahr"] is not None:
            qs = qs.filter(aufgabe__klausur__jahr=options["jahr"])
        if options["kursart"]:
            qs = qs.filter(aufgabe__klausur__kursart=options["kursart"])

        treffer = list(qs)
        self.stdout.write(f"{len(treffer)} Treffer für Bezeichnung {options['bezeichnung']!r}:\n")

        for t in treffer:
            k = t.aufgabe.klausur
            themen = ", ".join(th.kennung for th in t.themen.all())
            self.stdout.write(
                f"Teilaufgabe #{t.pk} | Klausur #{k.pk} ({k.fach.kuerzel} {k.jahr} "
                f"{k.kursart}) | Hilfsmittel={k.hilfsmittel} | Termin={k.termin} | "
                f"Status={k.status} | Aufgabe-Nr={t.aufgabe.nummer} | Seite={t.seite} | "
                f"Themen=[{themen}]"
            )
            self.stdout.write(f"  Text: {t.text[:150]}")
