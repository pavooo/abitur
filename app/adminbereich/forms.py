from accounts.models import Lehrkraft
from archiv.models import Fach, Teilaufgabe, Thema
from config.forms import TailwindFormMixin
from django import forms


class FachErstellenForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Fach
        fields = ["name", "kuerzel"]


class LehrkraftFaecherForm(forms.ModelForm):
    class Meta:
        model = Lehrkraft
        fields = ["faecher"]
        widgets = {"faecher": forms.CheckboxSelectMultiple}


class ZugangscodeErstellenForm(TailwindFormMixin, forms.Form):
    fach = forms.ModelChoiceField(queryset=Fach.objects.all(), label="Fach")
    bezeichnung = forms.CharField(label="Bezeichnung", max_length=200)
    ablaufdatum = forms.DateField(
        label="Ablaufdatum", widget=forms.DateInput(attrs={"type": "date"})
    )


class ImportUploadForm(TailwindFormMixin, forms.Form):
    paket = forms.FileField(
        label="Import-Paket (ZIP)",
        help_text=(
            "Erwartet wird eine ZIP-Datei mit manifest.json, optional taxonomie.json "
            "sowie klausuren/<id>.json und dateien/<id>.pdf (optional <id>-ewh.pdf). "
            "Details und ein Beispiel stehen unten."
        ),
    )


class KlausurLoeschenForm(TailwindFormMixin, forms.Form):
    """Bestätigungsdialog für das endgültige Löschen eines Entwurfs/einer eingereichten/
    abgelehnten Klausur: der Admin tippt den Titel ein, bevor inkl. Dateien gelöscht wird."""

    titel_bestaetigung = forms.CharField(label="Titel der Klausur zur Bestätigung")

    def __init__(self, *args, klausur, **kwargs):
        super().__init__(*args, **kwargs)
        self._klausur = klausur

    def clean_titel_bestaetigung(self):
        wert = self.cleaned_data["titel_bestaetigung"]
        if wert != self._klausur.titel:
            raise forms.ValidationError("Der eingegebene Titel stimmt nicht überein.")
        return wert


class AblehnenForm(TailwindFormMixin, forms.Form):
    kommentar = forms.CharField(
        label="Ablehnungskommentar", widget=forms.Textarea(attrs={"rows": 4})
    )


class TeilaufgabeKategorisierungForm(TailwindFormMixin, forms.ModelForm):
    """Themen-Pflege durch Admins (CLAUDE.md, Abschnitt Themen-Pflege durch Admins):
    bewusst nur Themen/Operatoren/Anforderungsbereich – Text, Punkte, Seite und Bereiche
    einer Teilaufgabe werden hier nie geändert, das ist Sache des Lehrkraft-Editors."""

    operatoren_text = forms.CharField(
        label="Operatoren",
        required=False,
        help_text="Durch Komma getrennt, z. B. „ermitteln, begründen“.",
    )

    class Meta:
        model = Teilaufgabe
        fields = ["anforderungsbereich", "themen"]
        widgets = {
            "anforderungsbereich": forms.RadioSelect,
            "themen": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, fach, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["anforderungsbereich"].required = False
        self.fields["themen"].queryset = Thema.objects.filter(fach=fach).order_by("kennung")
        if self.instance.pk:
            self.fields["operatoren_text"].initial = ", ".join(self.instance.operatoren)

    def clean_operatoren_text(self):
        roh = self.cleaned_data.get("operatoren_text", "")
        return [teil.strip() for teil in roh.split(",") if teil.strip()]

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.operatoren = self.cleaned_data["operatoren_text"]
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class LehrkraftLoeschenForm(TailwindFormMixin, forms.Form):
    """Bestätigungsdialog für die endgültige Löschung eines Lehrkraft-Kontos (CLAUDE.md,
    Abschnitt Lehrkräfte und Zugangscodes löschen): Der Admin tippt die E-Mail-Adresse
    ein. `unfertige_aktion`/`neuer_ersteller` werden nur gebraucht und validiert, wenn
    die Lehrkraft Entwürfe/eingereichte/abgelehnte Klausuren hat (`hat_unfertige`)."""

    UEBERTRAGEN = "uebertragen"
    MITLOESCHEN = "mitloeschen"
    AKTION_CHOICES = [
        (UEBERTRAGEN, "An einen Admin übertragen"),
        (MITLOESCHEN, "Mitlöschen (inkl. Dateien)"),
    ]

    email_bestaetigung = forms.CharField(label="E-Mail-Adresse zur Bestätigung")
    unfertige_aktion = forms.ChoiceField(
        label="Entwürfe/eingereichte/abgelehnte Klausuren",
        choices=AKTION_CHOICES,
        widget=forms.RadioSelect,
        required=False,
    )
    neuer_ersteller = forms.ModelChoiceField(
        label="Neuer Ersteller", queryset=Lehrkraft.objects.none(), required=False
    )

    def __init__(self, *args, lehrkraft, andere_admins, hat_unfertige, **kwargs):
        super().__init__(*args, **kwargs)
        self._lehrkraft = lehrkraft
        self._hat_unfertige = hat_unfertige
        self.fields["neuer_ersteller"].queryset = andere_admins
        if hat_unfertige:
            self.fields["unfertige_aktion"].required = True

    def clean_email_bestaetigung(self):
        wert = self.cleaned_data["email_bestaetigung"]
        if wert != self._lehrkraft.email:
            raise forms.ValidationError("Die eingegebene E-Mail-Adresse stimmt nicht überein.")
        return wert

    def clean(self):
        cleaned = super().clean()
        if (
            self._hat_unfertige
            and cleaned.get("unfertige_aktion") == self.UEBERTRAGEN
            and not cleaned.get("neuer_ersteller")
        ):
            self.add_error("neuer_ersteller", "Bitte einen Admin auswählen.")
        return cleaned


class MassenbearbeitungForm(TailwindFormMixin, forms.Form):
    """Massenbearbeitung je Fach (CLAUDE.md, Abschnitt Themen-Pflege durch Admins):
    betrifft immer die Teilaufgaben des Fachs, die aktuell `quelle_thema` tragen –
    „ersetzen“ entfernt es und vergibt `ziel_thema`, „zusätzlich vergeben“ lässt
    `quelle_thema` unangetastet und vergibt `ziel_thema` zusätzlich."""

    ERSETZEN = "ersetzen"
    ZUSAETZLICH = "zusaetzlich"
    MODUS_CHOICES = [
        (ERSETZEN, "Ersetzen (Quelle entfernen, Ziel vergeben)"),
        (ZUSAETZLICH, "Zusätzlich vergeben (Quelle bleibt, Ziel zusätzlich)"),
    ]

    quelle_thema = forms.ModelChoiceField(label="Thema (bisher)", queryset=Thema.objects.none())
    ziel_thema = forms.ModelChoiceField(label="Thema (neu)", queryset=Thema.objects.none())
    modus = forms.ChoiceField(label="Aktion", choices=MODUS_CHOICES, widget=forms.RadioSelect)

    def __init__(self, *args, fach, **kwargs):
        super().__init__(*args, **kwargs)
        themen = Thema.objects.filter(fach=fach).order_by("kennung")
        self.fields["quelle_thema"].queryset = themen
        self.fields["ziel_thema"].queryset = themen

    def clean(self):
        cleaned = super().clean()
        quelle = cleaned.get("quelle_thema")
        ziel = cleaned.get("ziel_thema")
        if quelle and ziel and quelle == ziel:
            raise forms.ValidationError("Thema (bisher) und Thema (neu) müssen sich unterscheiden.")
        return cleaned
