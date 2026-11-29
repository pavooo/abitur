"""Themen-Pflege durch Admins (CLAUDE.md, Abschnitt Themen-Pflege durch Admins):
Admins dürfen bei jeder Klausur unabhängig vom Status Themen/Operatoren/
Anforderungsbereich einer Teilaufgabe ändern, Text/Punkte/Seite/Bereiche bleiben
unangetastet, jede Änderung wird protokolliert, und Massenbearbeitung je Fach mit
Vorschau ist möglich.
"""

import pytest
from accounts.models import Lehrkraft
from archiv.models import AenderungsProtokoll, Aufgabe, Fach, Klausur, Teilaufgabe, Thema
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse


def dummy_pdf(name="klausur.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 Dummy", content_type="application/pdf")


@pytest.fixture
def fach(db):
    fach, _erstellt = Fach.objects.get_or_create(kuerzel="M", defaults={"name": "Mathematik"})
    return fach


@pytest.fixture
def admin_client(client, db, fach):
    admin = Lehrkraft.objects.create_user(
        email="admin@schule.de",
        password="s3hrGeheim!",
        status=Lehrkraft.Status.AKTIV,
        ist_admin=True,
    )
    admin.faecher.set([fach])
    client.force_login(admin)
    client.lehrkraft = admin
    return client


@pytest.fixture
def thema_a(fach):
    return Thema.objects.create(fach=fach, kennung="analysis.a", name="Thema A")


@pytest.fixture
def thema_b(fach):
    return Thema.objects.create(fach=fach, kennung="analysis.b", name="Thema B")


@pytest.fixture
def klausur_freigegeben(fach):
    return Klausur.objects.create(
        fach=fach,
        jahr=2024,
        kursart=Klausur.Kursart.LK,
        termin=Klausur.Termin.HAUPTTERMIN,
        titel="Analysis",
        hilfsmittel=Klausur.Hilfsmittel.TR,
        pdf=dummy_pdf(),
        status=Klausur.Status.FREIGEGEBEN,
    )


@pytest.fixture
def teilaufgabe(klausur_freigegeben, thema_a):
    aufgabe = Aufgabe.objects.create(
        klausur=klausur_freigegeben, nummer=1, pruefungsteil=Aufgabe.Pruefungsteil.MIT_HILFSMITTELN
    )
    ta = Teilaufgabe.objects.create(
        aufgabe=aufgabe,
        bezeichnung="1a",
        text="Ursprünglicher Text",
        seite=3,
        punkte=5,
        anforderungsbereich=Teilaufgabe.Anforderungsbereich.I,
    )
    ta.themen.set([thema_a])
    return ta


@pytest.mark.django_db
class TestThemenPflegeZugriff:
    def test_funktioniert_auch_fuer_freigegebene_klausur(
        self, admin_client, klausur_freigegeben, teilaufgabe
    ):
        response = admin_client.get(
            reverse("adminbereich:themen_pflege", args=[klausur_freigegeben.pk])
        )
        assert response.status_code == 200
        assert "1a" in response.content.decode()

    def test_zugeordnetes_thema_wird_angezeigt_und_nicht_erneut_vorgeschlagen(
        self, admin_client, klausur_freigegeben, teilaufgabe, thema_a
    ):
        """Regression: Vorschlags-Chips wurden zuvor wie zugeordnete Themen angezeigt
        und boten bereits zugeordnete Themen zusätzlich noch einmal als Vorschlag an."""
        teilaufgabe.text = "Hier geht es um Thema A."
        teilaufgabe.save(update_fields=["text"])

        response = admin_client.get(
            reverse("adminbereich:themen_pflege", args=[klausur_freigegeben.pk])
        )

        inhalt = response.content.decode()
        assert "Noch keine Themen zugeordnet." not in inhalt
        assert 'bg-slate-100 px-3 py-1 text-xs text-slate-700">Thema A</span>' in inhalt
        assert f'data-toggelt-wert="{thema_a.pk}"' not in inhalt

    def test_fachfremde_klausur_liefert_404(self, admin_client, db):
        anderes_fach, _ = Fach.objects.get_or_create(kuerzel="D", defaults={"name": "Deutsch"})
        klausur = Klausur.objects.create(
            fach=anderes_fach,
            jahr=2024,
            kursart=Klausur.Kursart.LK,
            termin=Klausur.Termin.HAUPTTERMIN,
            titel="Lyrik",
            hilfsmittel=Klausur.Hilfsmittel.TR,
            pdf=dummy_pdf(),
            status=Klausur.Status.FREIGEGEBEN,
        )
        response = admin_client.get(reverse("adminbereich:themen_pflege", args=[klausur.pk]))
        assert response.status_code == 404


@pytest.mark.django_db
class TestTeilaufgabeKategorisierungSpeichern:
    def test_themen_aenderung_wird_uebernommen_und_protokolliert(
        self, admin_client, klausur_freigegeben, teilaufgabe, thema_b
    ):
        response = admin_client.post(
            reverse(
                "adminbereich:teilaufgabe_kategorisierung_speichern",
                args=[klausur_freigegeben.pk, teilaufgabe.pk],
            ),
            {
                "anforderungsbereich": Teilaufgabe.Anforderungsbereich.I,
                "themen": [thema_b.pk],
                "operatoren_text": "",
            },
        )

        assert response.status_code == 302
        teilaufgabe.refresh_from_db()
        assert set(teilaufgabe.themen.all()) == {thema_b}

        protokoll = AenderungsProtokoll.objects.get(
            teilaufgabe=teilaufgabe, feld=AenderungsProtokoll.Feld.THEMEN
        )
        assert protokoll.alter_wert == "analysis.a"
        assert protokoll.neuer_wert == "analysis.b"
        assert protokoll.admin == admin_client.lehrkraft

    def test_text_punkte_seite_bleiben_unangetastet(
        self, admin_client, klausur_freigegeben, teilaufgabe, thema_b
    ):
        admin_client.post(
            reverse(
                "adminbereich:teilaufgabe_kategorisierung_speichern",
                args=[klausur_freigegeben.pk, teilaufgabe.pk],
            ),
            {
                "anforderungsbereich": Teilaufgabe.Anforderungsbereich.II,
                "themen": [thema_b.pk],
                "operatoren_text": "ermitteln",
            },
        )

        teilaufgabe.refresh_from_db()
        assert teilaufgabe.text == "Ursprünglicher Text"
        assert teilaufgabe.punkte == 5
        assert teilaufgabe.seite == 3

    def test_unveraendertes_feld_wird_nicht_protokolliert(
        self, admin_client, klausur_freigegeben, teilaufgabe
    ):
        admin_client.post(
            reverse(
                "adminbereich:teilaufgabe_kategorisierung_speichern",
                args=[klausur_freigegeben.pk, teilaufgabe.pk],
            ),
            {
                "anforderungsbereich": teilaufgabe.anforderungsbereich,
                "themen": [t.pk for t in teilaufgabe.themen.all()],
                "operatoren_text": "",
            },
        )

        assert not AenderungsProtokoll.objects.filter(teilaufgabe=teilaufgabe).exists()

    def test_operatoren_aenderung_wird_protokolliert(
        self, admin_client, klausur_freigegeben, teilaufgabe
    ):
        admin_client.post(
            reverse(
                "adminbereich:teilaufgabe_kategorisierung_speichern",
                args=[klausur_freigegeben.pk, teilaufgabe.pk],
            ),
            {
                "anforderungsbereich": teilaufgabe.anforderungsbereich,
                "themen": [t.pk for t in teilaufgabe.themen.all()],
                "operatoren_text": "ermitteln, begründen",
            },
        )

        teilaufgabe.refresh_from_db()
        assert teilaufgabe.operatoren == ["ermitteln", "begründen"]
        protokoll = AenderungsProtokoll.objects.get(
            teilaufgabe=teilaufgabe, feld=AenderungsProtokoll.Feld.OPERATOREN
        )
        assert protokoll.neuer_wert == "ermitteln, begründen"

    def test_setzt_manuell_geaendert_auf_klausur(
        self, admin_client, klausur_freigegeben, teilaufgabe, thema_b
    ):
        assert klausur_freigegeben.manuell_geaendert_am is None

        admin_client.post(
            reverse(
                "adminbereich:teilaufgabe_kategorisierung_speichern",
                args=[klausur_freigegeben.pk, teilaufgabe.pk],
            ),
            {
                "anforderungsbereich": Teilaufgabe.Anforderungsbereich.III,
                "themen": [thema_b.pk],
                "operatoren_text": "",
            },
        )

        klausur_freigegeben.refresh_from_db()
        assert klausur_freigegeben.manuell_geaendert_am is not None
        assert klausur_freigegeben.manuell_geaendert_von == admin_client.lehrkraft

    def test_fremde_teilaufgabe_liefert_404(self, admin_client, klausur_freigegeben, db):
        anderes_fach, _ = Fach.objects.get_or_create(kuerzel="D", defaults={"name": "Deutsch"})
        fremde_klausur = Klausur.objects.create(
            fach=anderes_fach,
            jahr=2024,
            kursart=Klausur.Kursart.LK,
            termin=Klausur.Termin.HAUPTTERMIN,
            titel="Fremd",
            hilfsmittel=Klausur.Hilfsmittel.TR,
            pdf=dummy_pdf(),
            status=Klausur.Status.FREIGEGEBEN,
        )
        fremde_aufgabe = Aufgabe.objects.create(
            klausur=fremde_klausur, nummer=1, pruefungsteil=Aufgabe.Pruefungsteil.MIT_HILFSMITTELN
        )
        fremde_teilaufgabe = Teilaufgabe.objects.create(aufgabe=fremde_aufgabe, bezeichnung="1a")

        response = admin_client.post(
            reverse(
                "adminbereich:teilaufgabe_kategorisierung_speichern",
                args=[klausur_freigegeben.pk, fremde_teilaufgabe.pk],
            ),
            {"anforderungsbereich": "", "themen": [], "operatoren_text": ""},
        )
        assert response.status_code == 404


@pytest.mark.django_db
class TestThemenMassenbearbeitung:
    def _teilaufgabe(self, klausur, nummer, bezeichnung, themen):
        aufgabe = Aufgabe.objects.create(
            klausur=klausur, nummer=nummer, pruefungsteil=Aufgabe.Pruefungsteil.MIT_HILFSMITTELN
        )
        ta = Teilaufgabe.objects.create(aufgabe=aufgabe, bezeichnung=bezeichnung)
        ta.themen.set(themen)
        return ta

    def test_vorschau_zeigt_betroffene_teilaufgaben_ohne_aenderung(
        self, admin_client, klausur_freigegeben, thema_a, thema_b, fach
    ):
        ta = self._teilaufgabe(klausur_freigegeben, 1, "1a", [thema_a])

        response = admin_client.post(
            reverse("adminbereich:themen_massenbearbeitung", args=[fach.pk]),
            {
                "quelle_thema": thema_a.pk,
                "ziel_thema": thema_b.pk,
                "modus": "ersetzen",
            },
        )

        assert response.status_code == 200
        ta.refresh_from_db()
        assert set(ta.themen.all()) == {thema_a}
        assert "1a" in response.content.decode()

    def test_ersetzen_entfernt_quelle_und_vergibt_ziel(
        self, admin_client, klausur_freigegeben, thema_a, thema_b, fach
    ):
        ta = self._teilaufgabe(klausur_freigegeben, 1, "1a", [thema_a])

        admin_client.post(
            reverse("adminbereich:themen_massenbearbeitung", args=[fach.pk]),
            {
                "quelle_thema": thema_a.pk,
                "ziel_thema": thema_b.pk,
                "modus": "ersetzen",
                "bestaetigt": "1",
            },
        )

        ta.refresh_from_db()
        assert set(ta.themen.all()) == {thema_b}
        protokoll = AenderungsProtokoll.objects.get(teilaufgabe=ta)
        assert protokoll.alter_wert == "analysis.a"
        assert protokoll.neuer_wert == "analysis.b"

    def test_zusaetzlich_behaelt_quelle_und_ergaenzt_ziel(
        self, admin_client, klausur_freigegeben, thema_a, thema_b, fach
    ):
        ta = self._teilaufgabe(klausur_freigegeben, 1, "1a", [thema_a])

        admin_client.post(
            reverse("adminbereich:themen_massenbearbeitung", args=[fach.pk]),
            {
                "quelle_thema": thema_a.pk,
                "ziel_thema": thema_b.pk,
                "modus": "zusaetzlich",
                "bestaetigt": "1",
            },
        )

        ta.refresh_from_db()
        assert set(ta.themen.all()) == {thema_a, thema_b}

    def test_nur_betroffene_teilaufgaben_werden_geaendert(
        self, admin_client, klausur_freigegeben, thema_a, thema_b, fach
    ):
        betroffen = self._teilaufgabe(klausur_freigegeben, 1, "1a", [thema_a])
        unbetroffen = self._teilaufgabe(klausur_freigegeben, 2, "2a", [thema_b])

        admin_client.post(
            reverse("adminbereich:themen_massenbearbeitung", args=[fach.pk]),
            {
                "quelle_thema": thema_a.pk,
                "ziel_thema": thema_b.pk,
                "modus": "ersetzen",
                "bestaetigt": "1",
            },
        )

        betroffen.refresh_from_db()
        unbetroffen.refresh_from_db()
        assert set(betroffen.themen.all()) == {thema_b}
        assert set(unbetroffen.themen.all()) == {thema_b}
        assert not AenderungsProtokoll.objects.filter(teilaufgabe=unbetroffen).exists()

    def test_gleiches_thema_als_quelle_und_ziel_wird_abgelehnt(self, admin_client, thema_a, fach):
        response = admin_client.post(
            reverse("adminbereich:themen_massenbearbeitung", args=[fach.pk]),
            {"quelle_thema": thema_a.pk, "ziel_thema": thema_a.pk, "modus": "ersetzen"},
        )
        assert response.status_code == 200
        assert "unterscheiden" in response.content.decode()


@pytest.mark.django_db
class TestImportWarnungBeiManuellerAenderung:
    def test_vorschau_zeigt_hinweis_fuer_manuell_geaenderte_klausur(
        self, admin_client, klausur_freigegeben
    ):
        from django.utils import timezone

        klausur_freigegeben.manuell_geaendert_am = timezone.now()
        klausur_freigegeben.manuell_geaendert_von = admin_client.lehrkraft
        klausur_freigegeben.save(update_fields=["manuell_geaendert_am", "manuell_geaendert_von"])

        from importer.vorschau import _zeile_fuer

        daten = {
            "id": "x",
            "fach": klausur_freigegeben.fach.kuerzel,
            "jahr": klausur_freigegeben.jahr,
            "kursart": klausur_freigegeben.kursart,
            "termin": klausur_freigegeben.termin,
            "titel": "Analysis",
            "hilfsmittel": klausur_freigegeben.hilfsmittel,
            "aufgaben": [
                {
                    "nummer": 1,
                    "seiten": [1, 1],
                    "pruefungsteil": "mit_hilfsmitteln",
                    "teilaufgaben": [
                        {"bezeichnung": "1a", "seite": 1, "text": "x", "anforderungsbereich": "I"}
                    ],
                }
            ],
        }

        class _Eintrag:
            id = "x"
            schema_fehler = []

        _Eintrag.daten = daten
        zeile = _zeile_fuer(_Eintrag(), klausur_freigegeben.fach.kuerzel, None)

        assert zeile.status == "aktualisiert"
        assert any("Manuell geändert am" in hinweis for hinweis in zeile.hinweise)
