"""Lehrkräfte und Zugangscodes endgültig löschen (CLAUDE.md, Abschnitt Lehrkräfte und
Zugangscodes löschen): Rechte, Schutz des letzten Admins, Schutz vor Selbstlöschung,
korrekte Behandlung der Klausuren, Pseudonymisierung aller Protokolltypen.
"""

import datetime

import pytest
from accounts.models import Lehrkraft, Loeschprotokoll, Zugangscode
from archiv.models import (
    AenderungsProtokoll,
    Aufgabe,
    Fach,
    Klausur,
    NachschreibZugriff,
    Teilaufgabe,
)
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from importer.models import Importprotokoll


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
def anderer_admin(db, fach):
    lehrkraft = Lehrkraft.objects.create_user(
        email="admin2@schule.de",
        password="s3hrGeheim!",
        status=Lehrkraft.Status.AKTIV,
        ist_admin=True,
    )
    lehrkraft.faecher.set([fach])
    return lehrkraft


@pytest.fixture
def normale_lehrkraft(db, fach):
    lehrkraft = Lehrkraft.objects.create_user(
        email="lehrkraft@schule.de", password="s3hrGeheim!", status=Lehrkraft.Status.AKTIV
    )
    lehrkraft.faecher.set([fach])
    return lehrkraft


def _klausur(fach, ersteller, status, jahr):
    return Klausur.objects.create(
        fach=fach,
        jahr=jahr,
        kursart=Klausur.Kursart.LK,
        termin=Klausur.Termin.HAUPTTERMIN,
        titel=f"Klausur {jahr}",
        hilfsmittel=Klausur.Hilfsmittel.TR,
        pdf=dummy_pdf(),
        status=status,
        ersteller=ersteller,
    )


@pytest.mark.django_db
class TestLehrkraftLoeschenRechte:
    def test_anonym_wird_zum_login_umgeleitet(self, client, normale_lehrkraft):
        response = client.get(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk])
        )
        assert response.status_code == 302
        assert reverse("accounts:login_waehlen") in response.url

    def test_lehrkraft_ohne_admin_recht_wird_abgelehnt(self, client, normale_lehrkraft):
        client.force_login(normale_lehrkraft)
        response = client.get(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk])
        )
        assert response.status_code == 403

    def test_admin_hat_zugriff(self, admin_client, normale_lehrkraft):
        response = admin_client.get(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk])
        )
        assert response.status_code == 200


@pytest.mark.django_db
class TestSchutzmechanismen:
    def test_admin_kann_sich_nicht_selbst_loeschen(self, admin_client):
        admin = admin_client.lehrkraft
        response = admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[admin.pk]),
            {"email_bestaetigung": admin.email},
            follow=True,
        )
        admin.refresh_from_db()
        assert admin.status == Lehrkraft.Status.AKTIV
        assert "nicht selbst löschen" in response.content.decode()

    def test_admin_loeschen_ist_erlaubt_wenn_ein_anderer_admin_uebrig_bleibt(
        self, admin_client, anderer_admin
    ):
        """Zwei Admins vorhanden (admin_client.lehrkraft und anderer_admin) – das
        Löschen von `anderer_admin` muss erlaubt sein, da danach noch einer übrig
        bleibt (im Unterschied zum nächsten Test, der bis auf einen reduziert)."""
        response = admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[anderer_admin.pk]),
            {"email_bestaetigung": anderer_admin.email},
        )
        assert response.status_code == 302
        anderer_admin.refresh_from_db()
        assert anderer_admin.status == Lehrkraft.Status.GELOESCHT

    def test_letzter_admin_kann_nicht_geloescht_werden(self, db):
        """Isolierter Test der Schutzfunktion selbst (nicht über die View): der
        `admin_erforderlich`-Zugriffsschutz verlangt, dass die ausführende Person
        selbst Admin ist – ist nur noch ein Admin übrig, ist das zwangsläufig
        dieselbe Person, sodass über die View „letzter Admin“ und „Selbstlöschung“
        nicht getrennt auslösbar sind. Die Schutzfunktion selbst prüft aber unabhängig
        davon, ob die zu löschende Lehrkraft die letzte verbleibende ist."""
        from adminbereich import loeschung

        einziger_admin = Lehrkraft.objects.create_user(
            email="einziger@schule.de",
            password="s3hrGeheim!",
            status=Lehrkraft.Status.AKTIV,
            ist_admin=True,
        )
        irgendeine_lehrkraft = Lehrkraft.objects.create_user(
            email="ausfuehrend@schule.de", password="s3hrGeheim!", status=Lehrkraft.Status.AKTIV
        )

        with pytest.raises(loeschung.LehrkraftLoeschenFehler, match="letzte Admin"):
            loeschung.lehrkraft_endgueltig_loeschen(
                admin=irgendeine_lehrkraft, lehrkraft=einziger_admin, unfertige_aktion=None
            )

        einziger_admin.refresh_from_db()
        assert einziger_admin.status == Lehrkraft.Status.AKTIV

    def test_falsche_email_bestaetigung_wird_abgelehnt(self, admin_client, normale_lehrkraft):
        response = admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": "falsch@schule.de"},
        )
        assert response.status_code == 200
        normale_lehrkraft.refresh_from_db()
        assert normale_lehrkraft.status == Lehrkraft.Status.AKTIV
        assert "stimmt nicht überein" in response.content.decode()


@pytest.mark.django_db
class TestAnonymisierung:
    def test_email_name_und_passwort_werden_entfernt(self, admin_client, normale_lehrkraft):
        normale_lehrkraft.vorname = "Max"
        normale_lehrkraft.nachname = "Mustermann"
        normale_lehrkraft.save()
        alte_pk = normale_lehrkraft.pk

        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": normale_lehrkraft.email},
        )

        normale_lehrkraft.refresh_from_db()
        assert normale_lehrkraft.status == Lehrkraft.Status.GELOESCHT
        assert normale_lehrkraft.vorname == ""
        assert normale_lehrkraft.nachname == ""
        assert normale_lehrkraft.email == f"geloescht-{alte_pk}@geloescht.invalid"
        assert not normale_lehrkraft.has_usable_password()
        assert normale_lehrkraft.anzeigename == f"gelöschte Lehrkraft #{alte_pk}"

    def test_geloeschtes_konto_kann_nicht_erneut_geloescht_werden(
        self, admin_client, normale_lehrkraft
    ):
        normale_lehrkraft.endgueltig_loeschen()
        response = admin_client.get(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk])
        )
        assert response.status_code == 302

    def test_loeschung_wird_protokolliert_ohne_email(self, admin_client, normale_lehrkraft):
        alte_pk = normale_lehrkraft.pk
        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": normale_lehrkraft.email},
        )

        protokoll = Loeschprotokoll.objects.get(
            art=Loeschprotokoll.Art.LEHRKRAFT, beschreibung=f"Lehrkraft #{alte_pk}"
        )
        assert protokoll.admin == admin_client.lehrkraft
        assert "@" not in protokoll.beschreibung


@pytest.mark.django_db
class TestKlausurBehandlung:
    def test_freigegebene_klausur_bleibt_erhalten_und_zeigt_geloescht(
        self, admin_client, normale_lehrkraft, fach
    ):
        klausur = _klausur(fach, normale_lehrkraft, Klausur.Status.FREIGEGEBEN, 2024)

        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": normale_lehrkraft.email},
        )

        klausur.refresh_from_db()
        assert klausur.ersteller_id == normale_lehrkraft.pk
        assert klausur.ersteller.anzeigename == f"gelöschte Lehrkraft #{normale_lehrkraft.pk}"

    def test_entwurf_wird_bei_uebertragen_an_neuen_ersteller_uebertragen(
        self, admin_client, normale_lehrkraft, anderer_admin, fach
    ):
        entwurf = _klausur(fach, normale_lehrkraft, Klausur.Status.ENTWURF, 2025)

        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {
                "email_bestaetigung": normale_lehrkraft.email,
                "unfertige_aktion": "uebertragen",
                "neuer_ersteller": anderer_admin.pk,
            },
        )

        entwurf.refresh_from_db()
        assert entwurf.ersteller == anderer_admin
        assert Klausur.objects.filter(pk=entwurf.pk).exists()

    def test_entwurf_wird_bei_mitloeschen_inkl_dateien_geloescht(
        self, admin_client, normale_lehrkraft, fach
    ):
        entwurf = _klausur(fach, normale_lehrkraft, Klausur.Status.ENTWURF, 2025)
        pdf_pfad = entwurf.pdf.path

        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": normale_lehrkraft.email, "unfertige_aktion": "mitloeschen"},
        )

        assert not Klausur.objects.filter(pk=entwurf.pk).exists()
        import os

        assert not os.path.exists(pdf_pfad)

    def test_eingereicht_und_abgelehnt_zaehlen_ebenfalls_als_unfertig(
        self, admin_client, normale_lehrkraft, anderer_admin, fach
    ):
        eingereicht = _klausur(fach, normale_lehrkraft, Klausur.Status.EINGEREICHT, 2026)
        abgelehnt = _klausur(fach, normale_lehrkraft, Klausur.Status.ABGELEHNT, 2027)

        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {
                "email_bestaetigung": normale_lehrkraft.email,
                "unfertige_aktion": "uebertragen",
                "neuer_ersteller": anderer_admin.pk,
            },
        )

        eingereicht.refresh_from_db()
        abgelehnt.refresh_from_db()
        assert eingereicht.ersteller == anderer_admin
        assert abgelehnt.ersteller == anderer_admin

    def test_ohne_gewaehlte_aktion_bei_vorhandenen_unfertigen_klausuren_schlaegt_fehl(
        self, admin_client, normale_lehrkraft, fach
    ):
        entwurf = _klausur(fach, normale_lehrkraft, Klausur.Status.ENTWURF, 2025)

        response = admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": normale_lehrkraft.email},
        )

        assert response.status_code == 200
        normale_lehrkraft.refresh_from_db()
        assert normale_lehrkraft.status == Lehrkraft.Status.AKTIV
        assert Klausur.objects.filter(pk=entwurf.pk, status=Klausur.Status.ENTWURF).exists()


@pytest.mark.django_db
class TestPseudonymisierungAllerProtokolltypen:
    def test_nachschreibzugriff_zeigt_geloeschte_lehrkraft(
        self, admin_client, normale_lehrkraft, fach
    ):
        klausur = _klausur(fach, normale_lehrkraft, Klausur.Status.FREIGEGEBEN, 2024)
        zugriff = NachschreibZugriff.objects.create(lehrkraft=normale_lehrkraft, klausur=klausur)

        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": normale_lehrkraft.email},
        )

        zugriff.refresh_from_db()
        assert zugriff.lehrkraft.anzeigename == f"gelöschte Lehrkraft #{normale_lehrkraft.pk}"

    def test_importprotokoll_zeigt_geloeschte_lehrkraft(self, admin_client, normale_lehrkraft):
        protokoll = Importprotokoll.objects.create(
            lehrkraft=normale_lehrkraft,
            paketname="paket.zip",
            ergebnis=Importprotokoll.Ergebnis.ERFOLGREICH,
        )

        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": normale_lehrkraft.email},
        )

        protokoll.refresh_from_db()
        assert protokoll.lehrkraft.anzeigename == f"gelöschte Lehrkraft #{normale_lehrkraft.pk}"

    def test_aenderungsprotokoll_zeigt_geloeschten_admin(self, admin_client, fach):
        zu_loeschender_admin = Lehrkraft.objects.create_user(
            email="admin3@schule.de",
            password="s3hrGeheim!",
            status=Lehrkraft.Status.AKTIV,
            ist_admin=True,
        )
        klausur = _klausur(fach, None, Klausur.Status.FREIGEGEBEN, 2024)
        aufgabe = Aufgabe.objects.create(
            klausur=klausur, nummer=1, pruefungsteil=Aufgabe.Pruefungsteil.MIT_HILFSMITTELN
        )
        teilaufgabe = Teilaufgabe.objects.create(aufgabe=aufgabe, bezeichnung="1a")
        eintrag = AenderungsProtokoll.objects.create(
            admin=zu_loeschender_admin,
            teilaufgabe=teilaufgabe,
            feld=AenderungsProtokoll.Feld.ANFORDERUNGSBEREICH,
            alter_wert="",
            neuer_wert="I",
        )

        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[zu_loeschender_admin.pk]),
            {"email_bestaetigung": zu_loeschender_admin.email},
        )

        eintrag.refresh_from_db()
        assert eintrag.admin.anzeigename == f"gelöschte Lehrkraft #{zu_loeschender_admin.pk}"


@pytest.mark.django_db
class TestZugangscodeLoeschen:
    def test_anonym_wird_zum_login_umgeleitet(self, client, fach):
        zugangscode, _klartext = Zugangscode.erstellen(
            fach=fach,
            bezeichnung="Code",
            ablaufdatum=timezone.localdate() + datetime.timedelta(days=30),
        )
        response = client.post(reverse("adminbereich:zugangscode_loeschen", args=[zugangscode.pk]))
        assert response.status_code == 302
        assert reverse("accounts:login_waehlen") in response.url

    def test_lehrkraft_ohne_admin_recht_wird_abgelehnt(self, client, normale_lehrkraft, fach):
        zugangscode, _klartext = Zugangscode.erstellen(
            fach=fach,
            bezeichnung="Code",
            ablaufdatum=timezone.localdate() + datetime.timedelta(days=30),
        )
        client.force_login(normale_lehrkraft)
        response = client.post(reverse("adminbereich:zugangscode_loeschen", args=[zugangscode.pk]))
        assert response.status_code == 403

    def test_admin_loescht_code_und_es_wird_protokolliert(self, admin_client, fach):
        zugangscode, _klartext = Zugangscode.erstellen(
            fach=fach,
            bezeichnung="Mathe-LK Abi 2027",
            ablaufdatum=timezone.localdate() + datetime.timedelta(days=30),
        )
        code_pk = zugangscode.pk

        response = admin_client.post(
            reverse("adminbereich:zugangscode_loeschen", args=[zugangscode.pk])
        )

        assert response.status_code == 302
        assert not Zugangscode.objects.filter(pk=code_pk).exists()
        protokoll = Loeschprotokoll.objects.get(art=Loeschprotokoll.Art.ZUGANGSCODE)
        assert "Mathe-LK Abi 2027" in protokoll.beschreibung
        assert protokoll.admin == admin_client.lehrkraft


@pytest.mark.django_db
class TestKlausurLoeschen:
    def test_anonym_wird_zum_login_umgeleitet(self, client, fach):
        entwurf = _klausur(fach, None, Klausur.Status.ENTWURF, 2025)
        response = client.get(reverse("adminbereich:klausur_loeschen", args=[entwurf.pk]))
        assert response.status_code == 302
        assert reverse("accounts:login_waehlen") in response.url

    def test_lehrkraft_ohne_admin_recht_wird_abgelehnt(self, client, normale_lehrkraft, fach):
        entwurf = _klausur(fach, normale_lehrkraft, Klausur.Status.ENTWURF, 2025)
        client.force_login(normale_lehrkraft)
        response = client.get(reverse("adminbereich:klausur_loeschen", args=[entwurf.pk]))
        assert response.status_code == 403

    def test_fremdes_fach_liefert_404(self, admin_client, normale_lehrkraft, db):
        anderes_fach, _ = Fach.objects.get_or_create(kuerzel="D", defaults={"name": "Deutsch"})
        fremde_klausur = _klausur(anderes_fach, normale_lehrkraft, Klausur.Status.ENTWURF, 2025)
        response = admin_client.get(
            reverse("adminbereich:klausur_loeschen", args=[fremde_klausur.pk])
        )
        assert response.status_code == 404

    def test_freigegebene_klausur_kann_nicht_geloescht_werden(
        self, admin_client, normale_lehrkraft, fach
    ):
        klausur = _klausur(fach, normale_lehrkraft, Klausur.Status.FREIGEGEBEN, 2024)
        response = admin_client.get(
            reverse("adminbereich:klausur_loeschen", args=[klausur.pk]), follow=True
        )
        assert "können hier nicht gelöscht werden" in response.content.decode()
        assert Klausur.objects.filter(pk=klausur.pk).exists()

    def test_falscher_titel_wird_abgelehnt(self, admin_client, normale_lehrkraft, fach):
        entwurf = _klausur(fach, normale_lehrkraft, Klausur.Status.ENTWURF, 2025)
        response = admin_client.post(
            reverse("adminbereich:klausur_loeschen", args=[entwurf.pk]),
            {"titel_bestaetigung": "Falscher Titel"},
        )
        assert response.status_code == 200
        assert "stimmt nicht überein" in response.content.decode()
        assert Klausur.objects.filter(pk=entwurf.pk).exists()

    @pytest.mark.parametrize(
        "status",
        [Klausur.Status.ENTWURF, Klausur.Status.EINGEREICHT, Klausur.Status.ABGELEHNT],
    )
    def test_entwurf_eingereicht_oder_abgelehnt_wird_inkl_dateien_geloescht(
        self, admin_client, normale_lehrkraft, fach, status
    ):
        klausur = _klausur(fach, normale_lehrkraft, status, 2025)
        pdf_pfad = klausur.pdf.path
        titel = klausur.titel

        response = admin_client.post(
            reverse("adminbereich:klausur_loeschen", args=[klausur.pk]),
            {"titel_bestaetigung": titel},
        )

        assert response.status_code == 302
        assert not Klausur.objects.filter(pk=klausur.pk).exists()
        import os

        assert not os.path.exists(pdf_pfad)

    def test_loeschung_wird_protokolliert(self, admin_client, normale_lehrkraft, fach):
        klausur = _klausur(fach, normale_lehrkraft, Klausur.Status.ENTWURF, 2025)
        titel = klausur.titel

        admin_client.post(
            reverse("adminbereich:klausur_loeschen", args=[klausur.pk]),
            {"titel_bestaetigung": titel},
        )

        protokoll = Loeschprotokoll.objects.get(art=Loeschprotokoll.Art.KLAUSUR)
        assert titel in protokoll.beschreibung
        assert protokoll.admin == admin_client.lehrkraft


@pytest.mark.django_db
class TestLoeschprotokollListe:
    def test_nur_admins_haben_zugriff(self, client, normale_lehrkraft):
        client.force_login(normale_lehrkraft)
        response = client.get(reverse("adminbereich:loeschprotokoll_liste"))
        assert response.status_code == 403

    def test_admin_sieht_protokoll(self, admin_client, normale_lehrkraft):
        admin_client.post(
            reverse("adminbereich:lehrkraft_loeschen", args=[normale_lehrkraft.pk]),
            {"email_bestaetigung": normale_lehrkraft.email},
        )
        response = admin_client.get(reverse("adminbereich:loeschprotokoll_liste"))
        assert response.status_code == 200
        assert f"Lehrkraft #{normale_lehrkraft.pk}" in response.content.decode()
