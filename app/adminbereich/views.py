from accounts.models import Lehrkraft, Loeschprotokoll, Zugangscode
from archiv.models import AenderungsProtokoll, Fach, Klausur, NachschreibZugriff, Teilaufgabe, Thema
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_POST
from editor import vorschlaege
from importer.models import Importprotokoll
from importer.paket import PaketFehler, entpacken
from importer.staging import neues_token, staging_aufraeumen, staging_verzeichnis
from importer.transaktion import importiere_paket
from importer.vorschau import berechne_vorschau

from . import loeschung
from .decorators import admin_erforderlich
from .forms import (
    AblehnenForm,
    FachErstellenForm,
    ImportUploadForm,
    KlausurLoeschenForm,
    LehrkraftFaecherForm,
    LehrkraftLoeschenForm,
    MassenbearbeitungForm,
    TeilaufgabeKategorisierungForm,
    ZugangscodeErstellenForm,
)

STAGING_TOKEN_SESSION_KEY = "import_staging_token"
STAGING_PAKETNAME_SESSION_KEY = "import_staging_paketname"


def _themenbaum(themen):
    """Baut aus der flachen Themenliste eines Fachs einen Baum (siehe
    `editor.views._themenbaum`, hier dupliziert, da `adminbereich` nicht von privaten
    Hilfsfunktionen aus `editor` abhängen soll). Hängt zusätzlich `.suchtext` an
    (Name + Synonyme, normalisiert) für das clientseitige Suchfeld."""
    je_id = {thema.id: thema for thema in themen}
    for thema in themen:
        thema.baum_kinder = []
        thema.suchtext = vorschlaege.normalisiere(" ".join([thema.name, *thema.synonyme]))
    wurzeln = []
    for thema in themen:
        if thema.eltern_id and thema.eltern_id in je_id:
            je_id[thema.eltern_id].baum_kinder.append(thema)
        else:
            wurzeln.append(thema)
    return wurzeln


def _klartext_code_nachricht(bezeichnung, klartext_code, *, hinweis_zusatz=""):
    return format_html(
        'Zugangscode für „{}“: <code class="rounded bg-slate-100 px-2 py-1 font-mono">{}</code> '
        '<button type="button" data-copy="{}" class="ml-2 underline">Kopieren</button> '
        "(wird nur jetzt angezeigt – bitte sofort notieren{}).",
        bezeichnung,
        klartext_code,
        klartext_code,
        hinweis_zusatz,
    )


@admin_erforderlich
def dashboard(request):
    kontext = {
        "anzahl_ausstehend": Lehrkraft.objects.filter(status=Lehrkraft.Status.AUSSTEHEND).count(),
        "anzahl_lehrkraefte": Lehrkraft.objects.count(),
        "anzahl_faecher": Fach.objects.count(),
        "anzahl_codes": Zugangscode.objects.count(),
        "anzahl_zur_freigabe": Klausur.objects.sichtbar_fuer(request, admin_pruefung=True)
        .filter(status=Klausur.Status.EINGEREICHT)
        .count(),
    }
    return render(request, "adminbereich/dashboard.html", kontext)


@admin_erforderlich
def lehrkraft_liste(request):
    lehrkraefte = Lehrkraft.objects.prefetch_related("faecher").all()
    return render(request, "adminbereich/lehrkraft_liste.html", {"lehrkraefte": lehrkraefte})


@admin_erforderlich
def lehrkraft_detail(request, pk):
    lehrkraft = get_object_or_404(Lehrkraft, pk=pk)

    if request.method == "POST":
        aktion = request.POST.get("aktion")
        if aktion == "freischalten":
            lehrkraft.status = Lehrkraft.Status.AKTIV
            lehrkraft.save(update_fields=["status"])
            messages.success(request, f"{lehrkraft.email} wurde freigeschaltet.")
        elif aktion == "sperren":
            lehrkraft.status = Lehrkraft.Status.GESPERRT
            lehrkraft.save(update_fields=["status"])
            messages.success(request, f"{lehrkraft.email} wurde gesperrt.")
        elif aktion == "admin_umschalten":
            lehrkraft.ist_admin = not lehrkraft.ist_admin
            lehrkraft.save(update_fields=["ist_admin"])
            messages.success(request, f"Admin-Recht für {lehrkraft.email} aktualisiert.")
        elif aktion == "faecher_speichern":
            faecher_form = LehrkraftFaecherForm(request.POST, instance=lehrkraft)
            if faecher_form.is_valid():
                faecher_form.save()
                messages.success(request, f"Fächer für {lehrkraft.email} aktualisiert.")
        return redirect("adminbereich:lehrkraft_detail", pk=lehrkraft.pk)

    faecher_form = LehrkraftFaecherForm(instance=lehrkraft)
    return render(
        request,
        "adminbereich/lehrkraft_detail.html",
        {
            "lehrkraft": lehrkraft,
            "faecher_form": faecher_form,
            "ist_letzter_admin": loeschung.ist_letzter_admin(lehrkraft),
        },
    )


@admin_erforderlich
def lehrkraft_loeschen(request, pk):
    lehrkraft = get_object_or_404(Lehrkraft, pk=pk)

    if lehrkraft.pk == request.user.pk:
        messages.error(request, "Sie können sich nicht selbst löschen.")
        return redirect("adminbereich:lehrkraft_detail", pk=pk)
    if loeschung.ist_letzter_admin(lehrkraft):
        messages.error(request, "Der letzte Admin kann nicht gelöscht werden.")
        return redirect("adminbereich:lehrkraft_detail", pk=pk)
    if lehrkraft.status == Lehrkraft.Status.GELOESCHT:
        messages.error(request, "Dieses Konto wurde bereits gelöscht.")
        return redirect("adminbereich:lehrkraft_detail", pk=pk)

    freigegebene_anzahl = Klausur.objects.filter(
        ersteller=lehrkraft, status=Klausur.Status.FREIGEGEBEN
    ).count()
    unfertige = Klausur.objects.filter(ersteller=lehrkraft, status__in=loeschung.UNFERTIGE_STATUS)
    andere_admins = (
        Lehrkraft.objects.filter(ist_admin=True)
        .exclude(pk=lehrkraft.pk)
        .exclude(status=Lehrkraft.Status.GELOESCHT)
    )

    if request.method == "POST":
        form = LehrkraftLoeschenForm(
            request.POST,
            lehrkraft=lehrkraft,
            andere_admins=andere_admins,
            hat_unfertige=unfertige.exists(),
        )
        if form.is_valid():
            try:
                loeschung.lehrkraft_endgueltig_loeschen(
                    admin=request.user,
                    lehrkraft=lehrkraft,
                    unfertige_aktion=form.cleaned_data.get("unfertige_aktion") or None,
                    neuer_ersteller=form.cleaned_data.get("neuer_ersteller"),
                )
            except loeschung.LehrkraftLoeschenFehler as exc:
                messages.error(request, str(exc))
                return redirect("adminbereich:lehrkraft_detail", pk=pk)
            messages.success(request, "Das Lehrkraft-Konto wurde endgültig gelöscht.")
            return redirect("adminbereich:lehrkraft_liste")
    else:
        form = LehrkraftLoeschenForm(
            lehrkraft=lehrkraft, andere_admins=andere_admins, hat_unfertige=unfertige.exists()
        )

    return render(
        request,
        "adminbereich/lehrkraft_loeschen.html",
        {
            "lehrkraft": lehrkraft,
            "form": form,
            "freigegebene_anzahl": freigegebene_anzahl,
            "unfertige": unfertige.select_related("fach"),
        },
    )


@admin_erforderlich
def fach_liste(request):
    if request.method == "POST":
        form = FachErstellenForm(request.POST)
        if form.is_valid():
            fach = form.save()
            messages.success(request, f"Fach „{fach.name}“ wurde angelegt.")
            return redirect("adminbereich:fach_liste")
    else:
        form = FachErstellenForm()

    faecher = Fach.objects.all()
    return render(request, "adminbereich/fach_liste.html", {"faecher": faecher, "form": form})


@admin_erforderlich
def zugangscode_liste(request):
    if request.method == "POST":
        form = ZugangscodeErstellenForm(request.POST)
        if form.is_valid():
            zugangscode, klartext_code = Zugangscode.erstellen(
                fach=form.cleaned_data["fach"],
                bezeichnung=form.cleaned_data["bezeichnung"],
                ablaufdatum=form.cleaned_data["ablaufdatum"],
            )
            messages.success(
                request, _klartext_code_nachricht(zugangscode.bezeichnung, klartext_code)
            )
            return redirect("adminbereich:zugangscode_liste")
    else:
        form = ZugangscodeErstellenForm()

    zugangscodes = Zugangscode.objects.select_related("fach").all()
    return render(
        request,
        "adminbereich/zugangscode_liste.html",
        {"zugangscodes": zugangscodes, "form": form},
    )


@admin_erforderlich
@require_POST
def zugangscode_sperren_umschalten(request, pk):
    zugangscode = get_object_or_404(Zugangscode, pk=pk)
    zugangscode.gesperrt = not zugangscode.gesperrt
    zugangscode.save(update_fields=["gesperrt"])
    if zugangscode.gesperrt:
        messages.success(request, f"Zugangscode „{zugangscode.bezeichnung}“ wurde gesperrt.")
    else:
        messages.success(request, f"Zugangscode „{zugangscode.bezeichnung}“ wurde entsperrt.")
    return redirect("adminbereich:zugangscode_liste")


@admin_erforderlich
@require_POST
def zugangscode_neu_generieren(request, pk):
    zugangscode = get_object_or_404(Zugangscode, pk=pk)
    klartext_code = zugangscode.code_neu_generieren()
    messages.success(
        request,
        _klartext_code_nachricht(
            zugangscode.bezeichnung,
            klartext_code,
            hinweis_zusatz="; der alte Code ist ab sofort ungültig",
        ),
    )
    return redirect("adminbereich:zugangscode_liste")


@admin_erforderlich
@require_POST
def zugangscode_loeschen(request, pk):
    zugangscode = get_object_or_404(Zugangscode, pk=pk)
    bezeichnung = zugangscode.bezeichnung
    loeschung.zugangscode_endgueltig_loeschen(admin=request.user, zugangscode=zugangscode)
    messages.success(request, f"Zugangscode „{bezeichnung}“ wurde endgültig gelöscht.")
    return redirect("adminbereich:zugangscode_liste")


@admin_erforderlich
def freigabe_liste(request):
    klausuren = (
        Klausur.objects.select_related("fach", "ersteller")
        .sichtbar_fuer(request, admin_pruefung=True)
        .filter(status=Klausur.Status.EINGEREICHT)
    )
    return render(request, "adminbereich/freigabe_liste.html", {"klausuren": klausuren})


@admin_erforderlich
def freigabe_detail(request, pk):
    # `sichtbar_fuer` beschränkt dies automatisch auf die Fächer des Admins (siehe
    # CLAUDE.md, Abschnitt Lehrkraft-Editor) – ein Admin kann so keine Klausur
    # fachfremder Lehrkräfte freigeben oder ablehnen. `admin_pruefung=True`, da gerade
    # eingereichte (noch nicht freigegebene) Klausuren fremder Lehrkräfte hier geprüft
    # werden müssen.
    klausur = get_object_or_404(
        Klausur.objects.select_related("fach", "ersteller").sichtbar_fuer(
            request, admin_pruefung=True
        ),
        pk=pk,
    )
    ablehnen_form = AblehnenForm()

    if request.method == "POST":
        aktion = request.POST.get("aktion")
        if klausur.status != Klausur.Status.EINGEREICHT:
            messages.error(
                request, "Nur eingereichte Klausuren können freigegeben oder abgelehnt werden."
            )
            return redirect("adminbereich:freigabe_liste")

        if aktion == "freigeben":
            klausur.status = Klausur.Status.FREIGEGEBEN
            klausur.ablehnungskommentar = ""
            klausur.save(update_fields=["status", "ablehnungskommentar"])
            messages.success(request, f"„{klausur.titel}“ wurde freigegeben.")
            return redirect("adminbereich:freigabe_liste")
        elif aktion == "ablehnen":
            ablehnen_form = AblehnenForm(request.POST)
            if ablehnen_form.is_valid():
                klausur.status = Klausur.Status.ABGELEHNT
                klausur.ablehnungskommentar = ablehnen_form.cleaned_data["kommentar"]
                klausur.save(update_fields=["status", "ablehnungskommentar"])
                messages.success(request, f"„{klausur.titel}“ wurde abgelehnt.")
                return redirect("adminbereich:freigabe_liste")

    aufgaben = klausur.aufgaben.prefetch_related("teilaufgaben__themen").all()
    return render(
        request,
        "adminbereich/freigabe_detail.html",
        {"klausur": klausur, "aufgaben": aufgaben, "ablehnen_form": ablehnen_form},
    )


@admin_erforderlich
def import_hochladen(request):
    alter_token = request.session.get(STAGING_TOKEN_SESSION_KEY)
    if alter_token:
        staging_aufraeumen(alter_token)
        del request.session[STAGING_TOKEN_SESSION_KEY]

    if request.method == "POST":
        form = ImportUploadForm(request.POST, request.FILES)
        if form.is_valid():
            hochgeladene_datei = form.cleaned_data["paket"]
            token = neues_token()
            staging_pfad = staging_verzeichnis(token)
            staging_pfad.mkdir(parents=True, exist_ok=True)
            zip_pfad = staging_pfad / "paket.zip"
            with open(zip_pfad, "wb") as ziel:
                for chunk in hochgeladene_datei.chunks():
                    ziel.write(chunk)

            try:
                paket = entpacken(zip_pfad, staging_pfad / "inhalt")
            except PaketFehler as exc:
                staging_aufraeumen(token)
                form.add_error(None, str(exc))
            else:
                vorschau = berechne_vorschau(paket)
                request.session[STAGING_TOKEN_SESSION_KEY] = token
                request.session[STAGING_PAKETNAME_SESSION_KEY] = hochgeladene_datei.name
                return render(
                    request,
                    "adminbereich/import_vorschau.html",
                    {"vorschau": vorschau, "paketname": hochgeladene_datei.name, "token": token},
                )
    else:
        form = ImportUploadForm()

    return render(request, "adminbereich/import_hochladen.html", {"form": form})


@admin_erforderlich
@require_POST
def import_bestaetigen(request):
    token = request.session.get(STAGING_TOKEN_SESSION_KEY)
    paketname = request.session.get(STAGING_PAKETNAME_SESSION_KEY, "paket.zip")
    gesendeter_token = request.POST.get("token")

    if not token or token != gesendeter_token:
        messages.error(
            request, "Der Importvorgang ist abgelaufen. Bitte das Paket erneut hochladen."
        )
        return redirect("adminbereich:import_hochladen")

    staging_pfad = staging_verzeichnis(token)
    try:
        paket = entpacken(staging_pfad / "paket.zip", staging_pfad / "inhalt")
        vorschau = berechne_vorschau(paket)
        if vorschau.hat_fehler:
            messages.error(request, "Das Paket enthält Fehler und wurde nicht importiert.")
            return redirect("adminbereich:import_hochladen")

        protokoll = importiere_paket(paket, lehrkraft=request.user, paketname=paketname)
    finally:
        staging_aufraeumen(token)
        request.session.pop(STAGING_TOKEN_SESSION_KEY, None)
        request.session.pop(STAGING_PAKETNAME_SESSION_KEY, None)

    if protokoll.ergebnis == Importprotokoll.Ergebnis.ERFOLGREICH:
        messages.success(
            request,
            f"Import erfolgreich: {protokoll.anzahl_neu} neu, "
            f"{protokoll.anzahl_aktualisiert} aktualisiert.",
        )
    else:
        messages.error(request, f"Import fehlgeschlagen: {protokoll.fehlermeldung}")
    return redirect("adminbereich:import_protokoll_liste")


@admin_erforderlich
def import_protokoll_liste(request):
    protokolle = Importprotokoll.objects.select_related("lehrkraft").all()
    return render(request, "adminbereich/import_protokoll_liste.html", {"protokolle": protokolle})


@admin_erforderlich
def nachschreib_protokoll_liste(request):
    zugriffe = NachschreibZugriff.objects.select_related(
        "lehrkraft", "klausur", "klausur__fach"
    ).all()
    return render(request, "adminbereich/nachschreib_protokoll_liste.html", {"zugriffe": zugriffe})


@admin_erforderlich
def klausur_liste(request):
    """Einstiegspunkt für die Themen-Pflege (CLAUDE.md, Abschnitt Themen-Pflege durch
    Admins): anders als `freigabe_liste` bewusst nicht auf Status „eingereicht“
    beschränkt – Admins pflegen Themen bei jeder Klausur, auch freigegebenen und per
    Admin-Import entstandenen. `sichtbar_fuer` beschränkt dies weiterhin auf die
    eigenen Fächer des Admins (und auf den Nachschreibmodus für Nachschreibtermine)."""
    klausuren = (
        Klausur.objects.select_related("fach", "ersteller")
        .sichtbar_fuer(request, admin_pruefung=True)
        .order_by("-jahr", "fach", "kursart", "hilfsmittel")
    )
    return render(request, "adminbereich/klausur_liste.html", {"klausuren": klausuren})


@admin_erforderlich
def klausur_loeschen(request, pk):
    """Endgültiges Löschen eines Entwurfs/einer eingereichten/abgelehnten Klausur aus
    der Themen-Pflege-Liste heraus. `sichtbar_fuer(admin_pruefung=True)` beschränkt dies
    auf die eigenen Fächer des Admins; freigegebene Klausuren sind hier nie wählbar
    (siehe `loeschung.klausur_endgueltig_loeschen`)."""
    klausur = get_object_or_404(
        Klausur.objects.select_related("fach").sichtbar_fuer(request, admin_pruefung=True), pk=pk
    )

    if klausur.status == Klausur.Status.FREIGEGEBEN:
        messages.error(request, "Freigegebene Klausuren können hier nicht gelöscht werden.")
        return redirect("adminbereich:klausur_liste")

    if request.method == "POST":
        form = KlausurLoeschenForm(request.POST, klausur=klausur)
        if form.is_valid():
            titel = klausur.titel
            loeschung.klausur_endgueltig_loeschen(admin=request.user, klausur=klausur)
            messages.success(request, f"„{titel}“ wurde endgültig gelöscht.")
            return redirect("adminbereich:klausur_liste")
    else:
        form = KlausurLoeschenForm(klausur=klausur)

    return render(
        request, "adminbereich/klausur_loeschen.html", {"klausur": klausur, "form": form}
    )


def _teilaufgaben_formulare(klausur, aufgaben):
    themen = list(Thema.objects.filter(fach=klausur.fach).order_by("kennung"))
    operatoren = vorschlaege.lade_operatoren(klausur.fach.name)

    formulare = {}
    for aufgabe in aufgaben:
        for teilaufgabe in aufgabe.teilaufgaben.all():
            ausgewaehlte_ids = {thema.pk for thema in teilaufgabe.themen.all()}
            vorschlag = None
            if teilaufgabe.text:
                # Nur noch nicht zugeordnete Themen vorschlagen (CLAUDE.md, Abschnitt
                # Regelbasierte Vorschläge: Vorschläge sind anklickbare Chips, keine
                # Zuordnung – bereits zugeordnete Themen gehören in die eigene Anzeige
                # oben, nicht nochmal als Vorschlag).
                themen_vorschlaege = [
                    vorschlag_eintrag
                    for vorschlag_eintrag in vorschlaege.schlage_themen_vor(
                        teilaufgabe.text, themen
                    )
                    if vorschlag_eintrag["thema_id"] not in ausgewaehlte_ids
                ]
                vorschlag = {
                    "anforderungsbereich": vorschlaege.schlage_anforderungsbereich_vor(
                        teilaufgabe.text, operatoren
                    ),
                    "themen": themen_vorschlaege,
                }
            formulare[teilaufgabe.pk] = {
                "form": TeilaufgabeKategorisierungForm(
                    instance=teilaufgabe,
                    fach=klausur.fach,
                    auto_id=f"id_admin_ta_{teilaufgabe.pk}_%s",
                ),
                "ausgewaehlte_ids": ausgewaehlte_ids,
                "vorschlag": vorschlag,
            }
    return formulare, _themenbaum(themen)


@admin_erforderlich
def themen_pflege(request, pk):
    klausur = get_object_or_404(
        Klausur.objects.select_related("fach").sichtbar_fuer(request, admin_pruefung=True), pk=pk
    )
    aufgaben = klausur.aufgaben.prefetch_related(
        "teilaufgaben__themen", "teilaufgaben__aenderungsprotokolle"
    ).order_by("nummer")
    formulare, wurzelthemen = _teilaufgaben_formulare(klausur, aufgaben)

    return render(
        request,
        "adminbereich/themen_pflege.html",
        {
            "klausur": klausur,
            "aufgaben": aufgaben,
            "wurzelthemen": wurzelthemen,
            "formulare": formulare,
        },
    )


def _aenderungen_protokollieren(
    *, admin, teilaufgabe, alte_themen, alte_operatoren, alter_afb
) -> None:
    neue_themen = sorted(teilaufgabe.themen.values_list("kennung", flat=True))
    if neue_themen != alte_themen:
        AenderungsProtokoll.objects.create(
            admin=admin,
            teilaufgabe=teilaufgabe,
            feld=AenderungsProtokoll.Feld.THEMEN,
            alter_wert=", ".join(alte_themen),
            neuer_wert=", ".join(neue_themen),
        )
    if teilaufgabe.operatoren != alte_operatoren:
        AenderungsProtokoll.objects.create(
            admin=admin,
            teilaufgabe=teilaufgabe,
            feld=AenderungsProtokoll.Feld.OPERATOREN,
            alter_wert=", ".join(alte_operatoren),
            neuer_wert=", ".join(teilaufgabe.operatoren),
        )
    if teilaufgabe.anforderungsbereich != alter_afb:
        AenderungsProtokoll.objects.create(
            admin=admin,
            teilaufgabe=teilaufgabe,
            feld=AenderungsProtokoll.Feld.ANFORDERUNGSBEREICH,
            alter_wert=alter_afb,
            neuer_wert=teilaufgabe.anforderungsbereich,
        )


@admin_erforderlich
@require_POST
def teilaufgabe_kategorisierung_speichern(request, pk, teilaufgabe_pk):
    klausur = get_object_or_404(
        Klausur.objects.select_related("fach").sichtbar_fuer(request, admin_pruefung=True), pk=pk
    )
    teilaufgabe = get_object_or_404(Teilaufgabe, pk=teilaufgabe_pk, aufgabe__klausur=klausur)

    alte_themen = sorted(teilaufgabe.themen.values_list("kennung", flat=True))
    alte_operatoren = list(teilaufgabe.operatoren)
    alter_afb = teilaufgabe.anforderungsbereich

    form = TeilaufgabeKategorisierungForm(request.POST, instance=teilaufgabe, fach=klausur.fach)
    if form.is_valid():
        form.save()
        _aenderungen_protokollieren(
            admin=request.user,
            teilaufgabe=teilaufgabe,
            alte_themen=alte_themen,
            alte_operatoren=alte_operatoren,
            alter_afb=alter_afb,
        )
        klausur.manuell_geaendert_am = timezone.now()
        klausur.manuell_geaendert_von = request.user
        klausur.save(update_fields=["manuell_geaendert_am", "manuell_geaendert_von"])
        messages.success(request, f"Teilaufgabe {teilaufgabe.bezeichnung} aktualisiert.")
    else:
        messages.error(request, f"Teilaufgabe {teilaufgabe.bezeichnung}: Eingabe ungültig.")
    return redirect("adminbereich:themen_pflege", pk=klausur.pk)


def _massenbearbeitung_ausfuehren(*, admin, betroffene, quelle, ziel, modus) -> int:
    anzahl = 0
    for teilaufgabe in betroffene:
        alte_themen = sorted(teilaufgabe.themen.values_list("kennung", flat=True))
        if modus == MassenbearbeitungForm.ERSETZEN:
            teilaufgabe.themen.remove(quelle)
        teilaufgabe.themen.add(ziel)
        _aenderungen_protokollieren(
            admin=admin,
            teilaufgabe=teilaufgabe,
            alte_themen=alte_themen,
            alte_operatoren=teilaufgabe.operatoren,
            alter_afb=teilaufgabe.anforderungsbereich,
        )
        teilaufgabe.aufgabe.klausur.manuell_geaendert_am = timezone.now()
        teilaufgabe.aufgabe.klausur.manuell_geaendert_von = admin
        teilaufgabe.aufgabe.klausur.save(
            update_fields=["manuell_geaendert_am", "manuell_geaendert_von"]
        )
        anzahl += 1
    return anzahl


@admin_erforderlich
def themen_massenbearbeitung(request, pk):
    fach = get_object_or_404(Fach, pk=pk)
    form = MassenbearbeitungForm(request.POST or None, fach=fach)
    vorschau = None
    vorschau_angezeigt = False

    if request.method == "POST" and form.is_valid():
        quelle = form.cleaned_data["quelle_thema"]
        ziel = form.cleaned_data["ziel_thema"]
        modus = form.cleaned_data["modus"]
        betroffene = (
            Teilaufgabe.objects.filter(aufgabe__klausur__fach=fach, themen=quelle)
            .select_related("aufgabe__klausur")
            .distinct()
        )

        if request.POST.get("bestaetigt") == "1":
            anzahl = _massenbearbeitung_ausfuehren(
                admin=request.user, betroffene=betroffene, quelle=quelle, ziel=ziel, modus=modus
            )
            messages.success(request, f"{anzahl} Teilaufgabe(n) aktualisiert.")
            return redirect("adminbereich:themen_massenbearbeitung", pk=fach.pk)

        vorschau = list(betroffene)
        vorschau_angezeigt = True

    return render(
        request,
        "adminbereich/themen_massenbearbeitung.html",
        {
            "fach": fach,
            "form": form,
            "vorschau": vorschau,
            "vorschau_angezeigt": vorschau_angezeigt,
        },
    )


@admin_erforderlich
def aenderungsprotokoll_liste(request):
    protokolle = AenderungsProtokoll.objects.select_related(
        "admin", "teilaufgabe__aufgabe__klausur__fach"
    ).all()
    return render(
        request, "adminbereich/aenderungsprotokoll_liste.html", {"protokolle": protokolle}
    )


@admin_erforderlich
def loeschprotokoll_liste(request):
    protokolle = Loeschprotokoll.objects.select_related("admin").all()
    return render(request, "adminbereich/loeschprotokoll_liste.html", {"protokolle": protokolle})
