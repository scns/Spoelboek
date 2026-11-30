from decimal import Decimal, ROUND_HALF_UP
from django.db import models
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator


class Filament(models.Model):
    merk = models.CharField(max_length=100)
    productlijn = models.CharField(max_length=120, blank=True)
    materiaal = models.CharField(max_length=40)
    kleur = models.CharField(max_length=100)
    hexkleur = models.TextField(blank=True, validators=[RegexValidator(
        r"\A#[0-9a-fA-F]{6}(?:, #[0-9a-fA-F]{6})*\Z",
        "Gebruik HEX-codes zoals #FF6600, #0044CC.",
    )])

    diameter = models.DecimalField(max_digits=4, decimal_places=2, default="1.75", validators=[MinValueValidator(0.01)])
    nozzle = models.CharField(max_length=60, blank=True)
    bed = models.CharField(max_length=60, blank=True)
    dichtheid = models.CharField(max_length=40, blank=True)
    bron = models.URLField(blank=True)
    notities = models.TextField(blank=True)

    class Meta:
        ordering = ["kleur", "merk", "pk"]

    @property
    def hexkleuren(self):
        return self.hexkleur.split(", ") if self.hexkleur else []

    def __str__(self):
        return f"{self.kleur} · {self.merk} · {self.materiaal}"


class Leverancier(models.Model):
    naam = models.CharField(max_length=120, unique=True)
    webshop = models.URLField(blank=True)
    notities = models.TextField(blank=True)

    class Meta:
        ordering = ["naam"]

    def __str__(self):
        return self.naam


class Aankoop(models.Model):
    leverancier = models.ForeignKey(Leverancier, on_delete=models.PROTECT)
    datum = models.DateField()
    bestelnummer = models.CharField(max_length=100, blank=True)
    valuta = models.CharField(max_length=3, default="EUR", validators=[RegexValidator(r"^[A-Z]{3}$")])
    verzending = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    korting = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    kortingspercentage = models.DecimalField(
        "korting (%)", max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    factuurlink = models.URLField(blank=True)

    class Meta:
        ordering = ["-datum", "-pk"]

    @property
    def filamentbedrag(self):
        return sum(
            regel.aantal * regel.prijs_per_rol for regel in self.regels.all()
            if regel.prijs_per_rol is not None
        )

    @property
    def prijzen_ontbreken(self):
        regels = list(self.regels.all())
        return not regels or any(regel.prijs_per_rol is None for regel in regels)

    @property
    def kortingsbedrag(self):
        if self.kortingspercentage is None:
            return self.korting
        if self.prijzen_ontbreken:
            return None
        return (self.filamentbedrag * self.kortingspercentage / 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )

    @property
    def totaal(self):
        if self.prijzen_ontbreken:
            return None
        return self.filamentbedrag + (self.verzending or 0) - (self.kortingsbedrag or 0)


class Aankoopregel(models.Model):
    aankoop = models.ForeignKey(Aankoop, on_delete=models.PROTECT, related_name="regels")
    filament = models.ForeignKey(Filament, on_delete=models.PROTECT, related_name="aankoopregels")
    aantal = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    gewicht_gram = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    prijs_per_rol = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])

    @property
    def prijs_per_kilo(self):
        if self.gewicht_gram and self.prijs_per_rol is not None:
            return self.prijs_per_rol * 1000 / self.gewicht_gram
        return None


class Rol(models.Model):
    filament = models.ForeignKey(Filament, on_delete=models.PROTECT, related_name="rollen")
    aankoopregel = models.ForeignKey(Aankoopregel, on_delete=models.PROTECT, null=True, blank=True)
    op = models.BooleanField(default=False)
    batch = models.CharField(max_length=80, blank=True)
    restgewicht_gram = models.PositiveIntegerField(null=True, blank=True)


class Proefprint(models.Model):
    filament = models.ForeignKey(Filament, on_delete=models.PROTECT, related_name="proefprints")
    code = models.CharField(max_length=30, unique=True)
    bewaarplek = models.CharField(max_length=120, blank=True)
    datum = models.DateField(null=True, blank=True)
    printer = models.CharField(max_length=100, blank=True)
    instellingen = models.TextField(blank=True)
    notities = models.TextField(blank=True)
    foto = models.BinaryField(blank=True, default=bytes, editable=False)

    class Meta:
        ordering = ["-pk"]


class Logboekregel(models.Model):
    tijdstip = models.DateTimeField(auto_now_add=True)
    gebruiker = models.CharField(max_length=150)
    actie = models.CharField(max_length=20)
    record = models.CharField(max_length=300)
    wijzigingen = models.JSONField(default=list)

    class Meta:
        ordering = ["-tijdstip", "-pk"]
