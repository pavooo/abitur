from django.urls import path

from . import views

app_name = "adminbereich"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("lehrkraefte/", views.lehrkraft_liste, name="lehrkraft_liste"),
    path("lehrkraefte/<int:pk>/", views.lehrkraft_detail, name="lehrkraft_detail"),
    path("lehrkraefte/<int:pk>/loeschen/", views.lehrkraft_loeschen, name="lehrkraft_loeschen"),
    path("faecher/", views.fach_liste, name="fach_liste"),
    path("codes/", views.zugangscode_liste, name="zugangscode_liste"),
    path(
        "codes/<int:pk>/sperren-umschalten/",
        views.zugangscode_sperren_umschalten,
        name="zugangscode_sperren_umschalten",
    ),
    path(
        "codes/<int:pk>/neu-generieren/",
        views.zugangscode_neu_generieren,
        name="zugangscode_neu_generieren",
    ),
    path("codes/<int:pk>/loeschen/", views.zugangscode_loeschen, name="zugangscode_loeschen"),
    path("freigabe/", views.freigabe_liste, name="freigabe_liste"),
    path("freigabe/<int:pk>/", views.freigabe_detail, name="freigabe_detail"),
    path("import/", views.import_hochladen, name="import_hochladen"),
    path("import/bestaetigen/", views.import_bestaetigen, name="import_bestaetigen"),
    path("import/protokoll/", views.import_protokoll_liste, name="import_protokoll_liste"),
    path(
        "nachschreibklausuren/protokoll/",
        views.nachschreib_protokoll_liste,
        name="nachschreib_protokoll_liste",
    ),
    path("klausuren/", views.klausur_liste, name="klausur_liste"),
    path("klausuren/<int:pk>/loeschen/", views.klausur_loeschen, name="klausur_loeschen"),
    path("klausuren/<int:pk>/themen-pflege/", views.themen_pflege, name="themen_pflege"),
    path(
        "klausuren/<int:pk>/themen-pflege/<int:teilaufgabe_pk>/",
        views.teilaufgabe_kategorisierung_speichern,
        name="teilaufgabe_kategorisierung_speichern",
    ),
    path(
        "faecher/<int:pk>/themen-massenbearbeitung/",
        views.themen_massenbearbeitung,
        name="themen_massenbearbeitung",
    ),
    path(
        "themen-aenderungsprotokoll/",
        views.aenderungsprotokoll_liste,
        name="aenderungsprotokoll_liste",
    ),
    path("loeschprotokoll/", views.loeschprotokoll_liste, name="loeschprotokoll_liste"),
]
