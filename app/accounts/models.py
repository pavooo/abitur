import secrets
import string

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone

CODE_ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "0O1I")


def _generiere_klartext_code(laenge=10):
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(laenge))


class LehrkraftManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("E-Mail-Adresse ist erforderlich.")
        email = self.normalize_email(email)
        lehrkraft = self.model(email=email, **extra_fields)
        lehrkraft.set_password(password)
        lehrkraft.save(using=self._db)
        return lehrkraft

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("status", Lehrkraft.Status.AKTIV)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser muss is_superuser=True haben.")
        return self.create_user(email, password, **extra_fields)


class Lehrkraft(AbstractBaseUser, PermissionsMixin):
    class Status(models.TextChoices):
        AUSSTEHEND = "ausstehend", "Ausstehend"
        AKTIV = "aktiv", "Aktiv"
        GESPERRT = "gesperrt", "Gesperrt"
        # Endgültig: keine Rückkehr von hier (CLAUDE.md, Abschnitt Lehrkräfte und
        # Zugangscodes löschen). Wird nie direkt gesetzt, sondern nur über
        # `anonymisieren()`.
        GELOESCHT = "geloescht", "Gelöscht"

    email = models.EmailField("E-Mail-Adresse", unique=True)
    vorname = models.CharField("Vorname", max_length=100, blank=True)
    nachname = models.CharField("Nachname", max_length=100, blank=True)
    status = models.CharField(
        "Status", max_length=20, choices=Status.choices, default=Status.AUSSTEHEND
    )
    ist_admin = models.BooleanField("Admin-Recht", default=False)
    faecher = models.ManyToManyField(
        "archiv.Fach", verbose_name="Fächer", related_name="lehrkraefte", blank=True
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)

    objects = LehrkraftManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = "Lehrkraft"
        verbose_name_plural = "Lehrkräfte"
        ordering = ["email"]

    def __str__(self):
        return self.email

    @property
    def is_active(self):
        """Immer True: ModelBackend.authenticate() lehnt inaktive Nutzer sonst schon vor
        confirm_login_allowed() ab, sodass unsere statusspezifischen Fehlermeldungen
        (ausstehend/gesperrt) nie angezeigt würden. Die eigentliche Freigabeprüfung
        übernehmen LehrkraftAuthenticationForm.confirm_login_allowed() beim Login und
        LehrkraftSessionMiddleware für bereits bestehende Sessions."""
        return True

    @property
    def is_staff(self):
        """Zugriff auf das (verborgene) Django-Admin bleibt Superusern vorbehalten."""
        return self.is_superuser

    @property
    def name(self):
        if self.vorname or self.nachname:
            return f"{self.vorname} {self.nachname}".strip()
        return self.email

    @property
    def anzeigename(self):
        """Überall dort verwenden, wo eine Lehrkraft angezeigt wird (auch über
        Protokoll-Fremdschlüssel wie `NachschreibZugriff.lehrkraft` oder
        `Klausur.ersteller`): zeigt nach `endgueltig_loeschen()` „gelöschte
        Lehrkraft #<id>“ statt der (dann anonymisierten) E-Mail-Adresse."""
        if self.status == self.Status.GELOESCHT:
            return f"gelöschte Lehrkraft #{self.pk}"
        return self.email

    def endgueltig_loeschen(self):
        """Anonymisierung in der bestehenden Datenbankzeile statt eines `DELETE`
        (CLAUDE.md, Abschnitt Lehrkräfte und Zugangscodes löschen): so bleiben
        Fremdschlüssel aus Protokollen gültig und weiterhin auswertbar, ohne
        personenbezogene Daten zu enthalten. Endgültig – `status` kehrt von
        `GELOESCHT` nie zurück. Beendet laufende Sessions automatisch über die
        bestehende `LehrkraftSessionMiddleware` (prüft bereits „Status ≠ aktiv“)."""
        self.email = f"geloescht-{self.pk}@geloescht.invalid"
        self.vorname = ""
        self.nachname = ""
        self.set_unusable_password()
        self.status = self.Status.GELOESCHT
        self.save(update_fields=["email", "vorname", "nachname", "password", "status"])


class Zugangscode(models.Model):
    fach = models.ForeignKey(
        "archiv.Fach", verbose_name="Fach", on_delete=models.PROTECT, related_name="zugangscodes"
    )
    bezeichnung = models.CharField("Bezeichnung", max_length=200)
    code_hash = models.CharField(max_length=255)
    ablaufdatum = models.DateField("Ablaufdatum")
    gesperrt = models.BooleanField("Gesperrt", default=False)
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Zugangscode"
        verbose_name_plural = "Zugangscodes"
        ordering = ["-erstellt_am"]

    def __str__(self):
        return f"{self.bezeichnung} ({self.fach.kuerzel})"

    def ist_gueltig(self):
        return not self.gesperrt and self.ablaufdatum >= timezone.localdate()

    def code_setzen(self, klartext_code):
        self.code_hash = make_password(klartext_code)

    def code_pruefen(self, klartext_code):
        return check_password(klartext_code, self.code_hash)

    @classmethod
    def erstellen(cls, *, fach, bezeichnung, ablaufdatum):
        klartext_code = _generiere_klartext_code()
        zugangscode = cls(fach=fach, bezeichnung=bezeichnung, ablaufdatum=ablaufdatum)
        zugangscode.code_setzen(klartext_code)
        zugangscode.save()
        return zugangscode, klartext_code

    def code_neu_generieren(self):
        """Erzeugt einen neuen Klartext-Code und ersetzt den gespeicherten Hash.
        Der alte Code wird dadurch sofort ungültig. Da nur der Hash gespeichert
        wird, ist das der einzige Weg, einem bestehenden Zugangscode nachträglich
        wieder einen bekannten Klartext zuzuordnen (siehe CLAUDE.md: Codes werden
        nur einmalig im Klartext angezeigt)."""
        klartext_code = _generiere_klartext_code()
        self.code_setzen(klartext_code)
        self.save(update_fields=["code_hash"])
        return klartext_code

    @classmethod
    def finde_gueltigen_code(cls, klartext_code):
        heute = timezone.localdate()
        kandidaten = cls.objects.filter(gesperrt=False, ablaufdatum__gte=heute)
        for kandidat in kandidaten:
            if kandidat.code_pruefen(klartext_code):
                return kandidat
        return None


class Loeschprotokoll(models.Model):
    """Protokoll jeder endgültigen Löschung eines Lehrkraft-Kontos oder Zugangscodes
    (CLAUDE.md, Abschnitt Lehrkräfte und Zugangscodes löschen): welcher Admin, wann,
    welches Konto – bewusst ohne personenbezogene Daten des gelöschten Kontos selbst
    (ein Zugangscode enthält ohnehin keine; eine gelöschte Lehrkraft wird nur über ihre
    ID benannt, nie über die – zum Zeitpunkt der Löschung ohnehin schon anonymisierte –
    E-Mail-Adresse)."""

    class Art(models.TextChoices):
        LEHRKRAFT = "lehrkraft", "Lehrkraft-Konto"
        ZUGANGSCODE = "zugangscode", "Zugangscode"
        KLAUSUR = "klausur", "Klausur"

    admin = models.ForeignKey(
        Lehrkraft,
        verbose_name="Admin",
        on_delete=models.PROTECT,
        related_name="ausgefuehrte_loeschungen",
    )
    art = models.CharField("Art", max_length=20, choices=Art.choices)
    beschreibung = models.CharField("Beschreibung", max_length=255)
    zeitpunkt = models.DateTimeField("Zeitpunkt", auto_now_add=True)

    class Meta:
        verbose_name = "Löschprotokoll"
        verbose_name_plural = "Löschprotokolle"
        ordering = ["-zeitpunkt"]

    def __str__(self):
        return f"{self.get_art_display()}: {self.beschreibung} ({self.zeitpunkt:%Y-%m-%d %H:%M})"
