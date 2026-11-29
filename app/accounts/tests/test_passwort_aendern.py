"""Passwort ändern im persönlichen Bereich einer Lehrkraft."""

import pytest
from django.urls import reverse

from accounts.models import Lehrkraft


@pytest.fixture
def lehrkraft(db):
    return Lehrkraft.objects.create_user(
        email="lehrkraft@schule.de", password="AltesPasswort123!", status=Lehrkraft.Status.AKTIV
    )


@pytest.mark.django_db
class TestPasswortAendern:
    def test_anonym_wird_zum_login_umgeleitet(self, client):
        response = client.get(reverse("accounts:passwort_aendern"))
        assert response.status_code == 302
        assert reverse("accounts:login_waehlen") in response.url

    def test_gueltige_aenderung_setzt_neues_passwort(self, client, lehrkraft):
        client.force_login(lehrkraft)

        response = client.post(
            reverse("accounts:passwort_aendern"),
            {
                "old_password": "AltesPasswort123!",
                "new_password1": "NeuesPasswort456!",
                "new_password2": "NeuesPasswort456!",
            },
        )

        assert response.status_code == 302
        lehrkraft.refresh_from_db()
        assert lehrkraft.check_password("NeuesPasswort456!")

    def test_session_bleibt_nach_aenderung_gueltig(self, client, lehrkraft):
        client.force_login(lehrkraft)

        client.post(
            reverse("accounts:passwort_aendern"),
            {
                "old_password": "AltesPasswort123!",
                "new_password1": "NeuesPasswort456!",
                "new_password2": "NeuesPasswort456!",
            },
        )

        response = client.get(reverse("accounts:lehrkraft_startseite"))
        assert response.wsgi_request.user.is_authenticated

    def test_falsches_aktuelles_passwort_wird_abgelehnt(self, client, lehrkraft):
        client.force_login(lehrkraft)

        response = client.post(
            reverse("accounts:passwort_aendern"),
            {
                "old_password": "Falsch!",
                "new_password1": "NeuesPasswort456!",
                "new_password2": "NeuesPasswort456!",
            },
        )

        assert response.status_code == 200
        lehrkraft.refresh_from_db()
        assert lehrkraft.check_password("AltesPasswort123!")

    def test_nicht_uebereinstimmende_neue_passwoerter_werden_abgelehnt(self, client, lehrkraft):
        client.force_login(lehrkraft)

        response = client.post(
            reverse("accounts:passwort_aendern"),
            {
                "old_password": "AltesPasswort123!",
                "new_password1": "NeuesPasswort456!",
                "new_password2": "AnderesPasswort789!",
            },
        )

        assert response.status_code == 200
        lehrkraft.refresh_from_db()
        assert lehrkraft.check_password("AltesPasswort123!")

    def test_zu_einfaches_passwort_wird_abgelehnt(self, client, lehrkraft):
        client.force_login(lehrkraft)

        response = client.post(
            reverse("accounts:passwort_aendern"),
            {
                "old_password": "AltesPasswort123!",
                "new_password1": "12345678",
                "new_password2": "12345678",
            },
        )

        assert response.status_code == 200
        lehrkraft.refresh_from_db()
        assert lehrkraft.check_password("AltesPasswort123!")
