"""Mehrdatei-Upload in Schritt 2 (CLAUDE.md, Abschnitt Mehrdatei-Upload): Entfernen,
Umsortieren und die dabei nötige Anpassung der Bereiche (Seite verschieben oder, wenn
nicht eindeutig bestimmbar, als „zu prüfen“ markieren statt stillschweigend falsch
zuzuordnen oder zu löschen).
"""

import pymupdf
import pytest
from accounts.models import Lehrkraft
from archiv.models import Aufgabe, Bereich, Fach, Klausur, PdfTeildatei
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from editor import vollstaendigkeit


def _echtes_pdf(seiten=1) -> bytes:
    dokument = pymupdf.open()
    for _ in range(seiten):
        dokument.new_page()
    daten = dokument.tobytes()
    dokument.close()
    return daten


def _pdf_upload(name="datei.pdf", seiten=1):
    return SimpleUploadedFile(name, _echtes_pdf(seiten), content_type="application/pdf")


@pytest.fixture
def fach(db):
    fach, _erstellt = Fach.objects.get_or_create(kuerzel="M", defaults={"name": "Mathematik"})
    return fach


@pytest.fixture
def lehrkraft_client(client, db, fach):
    lehrkraft = Lehrkraft.objects.create_user(
        email="lehrkraft@schule.de", password="s3hrGeheim!", status=Lehrkraft.Status.AKTIV
    )
    lehrkraft.faecher.set([fach])
    client.force_login(lehrkraft)
    client.lehrkraft = lehrkraft
    return client


@pytest.fixture
def klausur(fach, lehrkraft_client):
    return Klausur.objects.create(
        fach=fach,
        jahr=2025,
        kursart=Klausur.Kursart.LK,
        termin=Klausur.Termin.HAUPTTERMIN,
        titel="Analysis",
        hilfsmittel=Klausur.Hilfsmittel.TR,
        status=Klausur.Status.ENTWURF,
        ersteller=lehrkraft_client.lehrkraft,
    )


def _hochladen(client, klausur, zielfeld, *dateien):
    return client.post(
        reverse("editor:dateien_hochladen", args=[klausur.pk, zielfeld]), {"dateien": dateien}
    )


def _gesamtseitenzahl(klausur) -> int:
    klausur.refresh_from_db()
    dokument = pymupdf.open(stream=klausur.pdf.read(), filetype="pdf")
    try:
        return dokument.page_count
    finally:
        dokument.close()


@pytest.mark.django_db
class TestDateienHinzufuegen:
    def test_mehrere_dateien_fuer_erwartungshorizont(self, lehrkraft_client, klausur):
        _hochladen(lehrkraft_client, klausur, "pdf", _pdf_upload("klausur.pdf"))

        response = _hochladen(
            lehrkraft_client,
            klausur,
            "erwartungshorizont",
            _pdf_upload("ewh-a.pdf", seiten=2),
            _pdf_upload("ewh-b.pdf", seiten=1),
        )

        klausur.refresh_from_db()
        assert response.status_code == 302
        assert klausur.erwartungshorizont_pdf
        dokument = pymupdf.open(stream=klausur.erwartungshorizont_pdf.read(), filetype="pdf")
        try:
            assert dokument.page_count == 3
        finally:
            dokument.close()

    @override_settings(KLAUSUR_PDF_MAX_SEITEN=3)
    def test_kombiniertes_seitenlimit_blockiert_alles_oder_nichts(self, lehrkraft_client, klausur):
        _hochladen(lehrkraft_client, klausur, "pdf", _pdf_upload("a.pdf", seiten=2))

        response = _hochladen(lehrkraft_client, klausur, "pdf", _pdf_upload("b.pdf", seiten=2))

        assert response.status_code == 302
        klausur.refresh_from_db()
        # Die zweite Datei hätte die Gesamtseitenzahl auf 4 gebracht (> Limit 3) – sie
        # darf nicht teilweise übernommen worden sein, die erste Datei bleibt bestehen.
        namen = list(
            klausur.pdf_teildateien.filter(zielfeld="pdf").values_list(
                "original_dateiname", flat=True
            )
        )
        assert namen == ["a.pdf"]
        assert _gesamtseitenzahl(klausur) == 2

    def test_unbekanntes_zielfeld_liefert_404(self, lehrkraft_client, klausur):
        response = lehrkraft_client.post(
            reverse("editor:dateien_hochladen", args=[klausur.pk, "irgendwas"]),
            {"dateien": [_pdf_upload()]},
        )
        assert response.status_code == 404

    def test_fremde_klausur_liefert_404(self, lehrkraft_client, fach):
        andere_lehrkraft = Lehrkraft.objects.create_user(
            email="andere@schule.de", password="s3hrGeheim!", status=Lehrkraft.Status.AKTIV
        )
        andere_klausur = Klausur.objects.create(
            fach=fach,
            jahr=2026,
            kursart=Klausur.Kursart.LK,
            termin=Klausur.Termin.HAUPTTERMIN,
            titel="Fremd",
            hilfsmittel=Klausur.Hilfsmittel.TR,
            status=Klausur.Status.ENTWURF,
            ersteller=andere_lehrkraft,
        )

        response = _hochladen(lehrkraft_client, andere_klausur, "pdf", _pdf_upload())

        assert response.status_code == 404


@pytest.mark.django_db
class TestDateiEntfernen:
    def _aufgabe_mit_bereich(self, klausur, nummer, seite):
        aufgabe = Aufgabe.objects.create(
            klausur=klausur, nummer=nummer, pruefungsteil=Aufgabe.Pruefungsteil.MIT_HILFSMITTELN
        )
        Bereich.objects.create(aufgabe=aufgabe, seite=seite, x0=0, y0=0, x1=1, y1=1)
        return aufgabe

    def test_seiten_nach_der_entfernten_datei_werden_verschoben(self, lehrkraft_client, klausur):
        _hochladen(
            lehrkraft_client,
            klausur,
            "pdf",
            _pdf_upload("a.pdf", seiten=2),
            _pdf_upload("b.pdf", seiten=2),
        )
        # Aufgabe 1 liegt auf Seite 1 (in a.pdf), Aufgabe 2 auf Seite 3 (erste Seite
        # von b.pdf, Gesamt-PDF hat 4 Seiten: a.pdf=1-2, b.pdf=3-4).
        aufgabe_a = self._aufgabe_mit_bereich(klausur, 1, seite=1)
        aufgabe_b = self._aufgabe_mit_bereich(klausur, 2, seite=3)
        teildatei_a = klausur.pdf_teildateien.get(zielfeld="pdf", original_dateiname="a.pdf")

        response = lehrkraft_client.post(
            reverse("editor:datei_loeschen", args=[klausur.pk, "pdf", teildatei_a.pk])
        )

        assert response.status_code == 302
        assert _gesamtseitenzahl(klausur) == 2
        bereich_a = aufgabe_a.bereiche.get()
        bereich_b = aufgabe_b.bereiche.get()
        # a.pdf (2 Seiten) wurde entfernt: Bereich auf Seite 1 war darin -> nicht mehr
        # eindeutig bestimmbar -> zu prüfen. Bereich auf Seite 3 (in b.pdf, jetzt die
        # einzige Teildatei) rutscht auf Seite 1.
        assert bereich_a.zu_pruefen is True
        assert bereich_b.zu_pruefen is False
        assert bereich_b.seite == 1

    def test_entfernte_datei_wird_von_festplatte_geloescht(self, lehrkraft_client, klausur):
        _hochladen(lehrkraft_client, klausur, "pdf", _pdf_upload("a.pdf"))
        teildatei = klausur.pdf_teildateien.get(zielfeld="pdf")
        pfad = teildatei.datei.path

        lehrkraft_client.post(
            reverse("editor:datei_loeschen", args=[klausur.pk, "pdf", teildatei.pk])
        )

        import os

        assert not os.path.exists(pfad)
        assert not PdfTeildatei.objects.filter(pk=teildatei.pk).exists()

    def test_letzte_datei_entfernen_leert_klausur_pdf(self, lehrkraft_client, klausur):
        _hochladen(lehrkraft_client, klausur, "pdf", _pdf_upload("a.pdf"))
        teildatei = klausur.pdf_teildateien.get(zielfeld="pdf")

        lehrkraft_client.post(
            reverse("editor:datei_loeschen", args=[klausur.pk, "pdf", teildatei.pk])
        )

        klausur.refresh_from_db()
        assert not klausur.pdf


@pytest.mark.django_db
class TestDateienSortieren:
    def _aufgabe_mit_bereich(self, klausur, nummer, seite):
        aufgabe = Aufgabe.objects.create(
            klausur=klausur, nummer=nummer, pruefungsteil=Aufgabe.Pruefungsteil.MIT_HILFSMITTELN
        )
        Bereich.objects.create(aufgabe=aufgabe, seite=seite, x0=0, y0=0, x1=1, y1=1)
        return aufgabe

    def test_pfeil_button_vertauscht_zwei_dateien_und_verschiebt_bereiche(
        self, lehrkraft_client, klausur
    ):
        _hochladen(
            lehrkraft_client,
            klausur,
            "pdf",
            _pdf_upload("a.pdf", seiten=2),
            _pdf_upload("b.pdf", seiten=1),
        )
        # Gesamt-PDF: a.pdf=1-2, b.pdf=3. Bereich auf Seite 3 liegt in b.pdf.
        aufgabe = self._aufgabe_mit_bereich(klausur, 1, seite=3)
        teildatei_b = klausur.pdf_teildateien.get(zielfeld="pdf", original_dateiname="b.pdf")

        response = lehrkraft_client.post(
            reverse("editor:dateien_verschieben", args=[klausur.pk, "pdf", teildatei_b.pk]),
            {"richtung": "hoch"},
        )

        assert response.status_code == 302
        klausur.refresh_from_db()
        namen = list(
            klausur.pdf_teildateien.filter(zielfeld="pdf")
            .order_by("reihenfolge")
            .values_list("original_dateiname", flat=True)
        )
        assert namen == ["b.pdf", "a.pdf"]
        # b.pdf steht jetzt an erster Stelle (Seite 1); der Bereich folgt dorthin.
        bereich = aufgabe.bereiche.get()
        assert bereich.seite == 1
        assert bereich.zu_pruefen is False
        aufgabe.refresh_from_db()
        assert aufgabe.seite_von == 1

    def test_hoch_am_anfang_aendert_nichts(self, lehrkraft_client, klausur):
        _hochladen(
            lehrkraft_client,
            klausur,
            "pdf",
            _pdf_upload("a.pdf"),
            _pdf_upload("b.pdf"),
        )
        teildatei_a = klausur.pdf_teildateien.get(zielfeld="pdf", original_dateiname="a.pdf")

        response = lehrkraft_client.post(
            reverse("editor:dateien_verschieben", args=[klausur.pk, "pdf", teildatei_a.pk]),
            {"richtung": "hoch"},
        )

        assert response.status_code == 302
        namen = list(
            klausur.pdf_teildateien.filter(zielfeld="pdf")
            .order_by("reihenfolge")
            .values_list("original_dateiname", flat=True)
        )
        assert namen == ["a.pdf", "b.pdf"]

    def test_sortieren_mit_vollstaendiger_reihenfolge(self, lehrkraft_client, klausur):
        _hochladen(
            lehrkraft_client,
            klausur,
            "pdf",
            _pdf_upload("a.pdf"),
            _pdf_upload("b.pdf"),
            _pdf_upload("c.pdf"),
        )
        teildateien = {
            t.original_dateiname: t for t in klausur.pdf_teildateien.filter(zielfeld="pdf")
        }
        neue_reihenfolge = ",".join(
            str(teildateien[name].pk) for name in ["c.pdf", "a.pdf", "b.pdf"]
        )

        response = lehrkraft_client.post(
            reverse("editor:dateien_sortieren", args=[klausur.pk, "pdf"]),
            {"reihenfolge": neue_reihenfolge},
        )

        assert response.status_code == 302
        namen = list(
            klausur.pdf_teildateien.filter(zielfeld="pdf")
            .order_by("reihenfolge")
            .values_list("original_dateiname", flat=True)
        )
        assert namen == ["c.pdf", "a.pdf", "b.pdf"]

    def test_unvollstaendige_reihenfolge_liefert_404(self, lehrkraft_client, klausur):
        _hochladen(lehrkraft_client, klausur, "pdf", _pdf_upload("a.pdf"), _pdf_upload("b.pdf"))
        teildatei_a = klausur.pdf_teildateien.get(zielfeld="pdf", original_dateiname="a.pdf")

        response = lehrkraft_client.post(
            reverse("editor:dateien_sortieren", args=[klausur.pk, "pdf"]),
            {"reihenfolge": str(teildatei_a.pk)},
        )

        assert response.status_code == 404


@pytest.mark.django_db
class TestVollstaendigkeitMitZuPruefen:
    def test_bereich_zu_pruefen_blockiert_einreichen(self, klausur):
        aufgabe = Aufgabe.objects.create(
            klausur=klausur, nummer=1, pruefungsteil=Aufgabe.Pruefungsteil.MIT_HILFSMITTELN
        )
        from archiv.models import Teilaufgabe

        teilaufgabe = Teilaufgabe.objects.create(
            aufgabe=aufgabe,
            bezeichnung="1a",
            text="Text",
            seite=1,
            anforderungsbereich=Teilaufgabe.Anforderungsbereich.I,
        )
        Bereich.objects.create(
            teilaufgabe=teilaufgabe, seite=1, x0=0, y0=0, x1=1, y1=1, zu_pruefen=True
        )
        klausur.pdf = _pdf_upload()
        klausur.save(update_fields=["pdf"])

        pruefung = vollstaendigkeit.pruefe(klausur)

        assert not pruefung.ist_vollstaendig
        assert any("zu prüfen" in luecke for luecke in pruefung.pflicht_luecken)
