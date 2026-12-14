from decimal import Decimal, ROUND_HALF_UP
from django.db import models
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator


from .labelformaten import KEUZES, STANDAARD
from .tracktrace import volgurl


class Filament(models.Model):
    merk = models.CharField(max_length=100)
    productlijn = models.CharField(max_length=120, blank=True)
    materiaal = models.CharField(max_length=40)
    kleur = models.CharField(max_length=100)
    hexkleur = models.TextField(blank=True, validators=[RegexValidator(
        r"\A#[0-9a-fA-F]{6}(?:, #[0-9a-fA-F]{6})*\Z",
        "Gebruik HEX-codes zoals #FF6600, #0044CC.",
    )])

    minimumvoorraad_gram = models.PositiveIntegerField("minimum vrije voorraad (g)", null=True, blank=True)

    barcode = models.CharField(max_length=80, unique=True, null=True, blank=True)
    sku = models.CharField("SKU", max_length=80, blank=True)
    eigen_velden = models.JSONField(default=dict, blank=True, editable=False)

    bannerfoto = models.ForeignKey("Proefprintfoto", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    banner_x = models.PositiveSmallIntegerField(default=50, validators=[MaxValueValidator(100)])
    banner_y = models.PositiveSmallIntegerField(default=50, validators=[MaxValueValidator(100)])
    banner_zoom = models.PositiveSmallIntegerField(default=100, validators=[MinValueValidator(100), MaxValueValidator(300)])

    @property
    def bannerfoto_nummer(self):
        if self.bannerfoto_id:
            return self.bannerfoto_id
        if hasattr(self, "automatische_bannerfoto"):
            return self.automatische_bannerfoto
        return Proefprintfoto.objects.filter(proefprint__filament=self).order_by("-proefprint_id", "pk").values_list("pk", flat=True).first()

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
    opdracht = models.ForeignKey("Opdracht", on_delete=models.SET_NULL, null=True, blank=True, related_name="aankopen")
    leverancier = models.ForeignKey(Leverancier, on_delete=models.PROTECT)
    datum = models.DateField()
    verwachte_leverdatum = models.DateField(null=True, blank=True)
    bestelnummer = models.CharField(max_length=100, blank=True)
    valuta = models.CharField(max_length=3, default="EUR", validators=[RegexValidator(r"^[A-Z]{3}$")])
    verzending = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    korting = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    kortingspercentage = models.DecimalField(
        "korting (%)", max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    factuurlink = models.URLField(blank=True)

    vervoerder = models.CharField(max_length=100, blank=True)
    trackingcode = models.CharField("track-and-tracecode", max_length=160, blank=True)
    trackinglink = models.URLField("track-and-tracelink", blank=True)
    trackingpostcode = models.CharField("postcode van het afleveradres", max_length=20, blank=True)

    @property
    def tracktrace_url(self):
        return volgurl(self.vervoerder, self.trackingcode, self.trackinglink, self.trackingpostcode)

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
    binnen = models.BooleanField(default=True, verbose_name="ontvangststatus")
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


    @property
    def inkoopprijs_inclusief_per_rol(self):
        if self.prijs_per_rol is None:
            return None
        aankoop = self.aankoop
        if not (aankoop.verzending or aankoop.korting or aankoop.kortingspercentage):
            return self.prijs_per_rol
        totaal = aankoop.totaal
        if totaal is None or totaal < 0:
            return None
        subtotaal = aankoop.filamentbedrag
        if subtotaal:
            aandeel = self.prijs_per_rol / subtotaal
        else:
            aantal = sum(regel.aantal for regel in aankoop.regels.all())
            if not aantal:
                return None
            aandeel = Decimal(1) / aantal
        return totaal * aandeel

    @property
    def inkoopprijs_inclusief_per_kilo(self):
        prijs = self.inkoopprijs_inclusief_per_rol
        return prijs * 1000 / self.gewicht_gram if prijs is not None and self.gewicht_gram else None


class RollenQuerySet(models.QuerySet):
    def binnen(self):
        return self.exclude(aankoopregel__binnen=False)

    def op_voorraad(self):
        return self.binnen().filter(op=False, gearchiveerd=False)


class Rol(models.Model):
    objects = RollenQuerySet.as_manager()

    filament = models.ForeignKey(Filament, on_delete=models.PROTECT, related_name="rollen")
    aankoopregel = models.ForeignKey(Aankoopregel, on_delete=models.PROTECT, null=True, blank=True)
    alleen_hexkleur = models.BooleanField("Gebruik alleen HEX-kleur op de rolkaart", default=False)
    op = models.BooleanField(default=False)
    batch = models.CharField(max_length=80, blank=True)
    verzegeld = models.BooleanField(default=False)
    gearchiveerd = models.BooleanField(default=False)
    geopend_op = models.DateField("geopend op", null=True, blank=True)
    leeggewicht_gram = models.PositiveIntegerField("leeggewicht van de spoel (g)", null=True, blank=True)
    restgewicht_gram = models.PositiveIntegerField(null=True, blank=True)

    @property
    def gebruiksstatus(self):
        if self.gearchiveerd:
            return "Gearchiveerd"
        if self.op:
            return "Leeg"
        if self.verzegeld:
            return "Verzegeld"
        if self.geopend_op:
            return "Geopend"
        return "—"

    @property
    def besteld(self):
        return bool(self.aankoopregel_id and not self.aankoopregel.binnen)


class Droogbeurt(models.Model):
    rol = models.ForeignKey(Rol, on_delete=models.CASCADE, related_name="droogbeurten")
    gedroogd_op = models.DateField()
    temperatuur = models.PositiveSmallIntegerField("temperatuur (°C)", validators=[MinValueValidator(1), MaxValueValidator(250)])
    duur_minuten = models.PositiveIntegerField("duur (minuten)", validators=[MinValueValidator(1), MaxValueValidator(10080)])
    notities = models.TextField(blank=True)

    class Meta:
        ordering = ["-gedroogd_op", "-pk"]

    def __str__(self):
        return f"Rol {self.rol_id} · {self.gedroogd_op:%d-%m-%Y}"


class Proefprint(models.Model):
    filament = models.ForeignKey(Filament, on_delete=models.PROTECT, related_name="proefprints")
    code = models.CharField(max_length=30, unique=True, editable=False)
    bewaarplek = models.CharField(max_length=120, blank=True)
    datum = models.DateField(null=True, blank=True)
    printer = models.CharField(max_length=100, blank=True)
    instellingen = models.TextField(blank=True)
    notities = models.TextField(blank=True)

    class Meta:
        ordering = ["-pk"]


class Proefprintfoto(models.Model):
    proefprint = models.ForeignKey(Proefprint, on_delete=models.CASCADE, related_name="fotos")
    afbeelding = models.BinaryField(editable=False)

    breedte = models.PositiveIntegerField(null=True, editable=False)
    hoogte = models.PositiveIntegerField(null=True, editable=False)
    bestandsgrootte = models.PositiveIntegerField(null=True, editable=False)
    webp = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"Proefprint {self.proefprint.code} · foto {self.pk}"


class ProefprintNummerReeks(models.Model):
    laatst = models.PositiveBigIntegerField(default=0)


class Logboekregel(models.Model):
    tijdstip = models.DateTimeField(auto_now_add=True)
    gebruiker = models.CharField(max_length=150)
    actie = models.CharField(max_length=20)
    record = models.CharField(max_length=300)
    wijzigingen = models.JSONField(default=list)

    class Meta:
        ordering = ["-tijdstip", "-pk"]


class Printer(models.Model):
    naam = models.CharField(max_length=100, unique=True)
    type_printer = models.CharField("type printer", max_length=120, blank=True)
    kostprijs_per_uur = models.DecimalField(max_digits=9, decimal_places=2, validators=[MinValueValidator(0)])
    valuta = models.CharField(max_length=3, default="EUR", validators=[RegexValidator(r"^[A-Z]{3}$")])
    creality_ip = models.GenericIPAddressField("Creality-IP-adres", protocol="IPv4", blank=True, null=True)
    aantal_cfs = models.PositiveSmallIntegerField(
        "aantal CFS-boxen", null=True, blank=True, validators=[MaxValueValidator(4)],
        help_text="Kies 0 t/m 4 om de sleuven automatisch aan te maken. Laat leeg voor handmatig beheerde posities.",
    )
    eerste_cfs_box = models.PositiveSmallIntegerField(
        "eerste CFS-box-ID", default=1, validators=[MaxValueValidator(252)],
        help_text="Meestal 1. Gebruik het eerste box-ID dat je printer meldt.",
    )
    notities = models.TextField(blank=True)

    class Meta:
        ordering = ["naam"]
        verbose_name_plural = "printers"

    def cfs_boxen(self):
        return range(self.eerste_cfs_box, self.eerste_cfs_box + (self.aantal_cfs or 0))

    def actieve_posities(self):
        if self.aantal_cfs is None:
            return self.posities.all()
        return self.posities.filter(models.Q(cfs_box__isnull=True) | models.Q(cfs_box__in=self.cfs_boxen()))

    def __str__(self):
        return self.naam


class Klant(models.Model):
    naam = models.CharField(max_length=160)
    contactpersoon = models.CharField(max_length=120, blank=True)
    email = models.EmailField("e-mailadres", blank=True)
    telefoon = models.CharField(max_length=40, blank=True)
    verzendadres = models.TextField("verzendstraat en extra adresregel", blank=True)
    verzendhuisnummer = models.CharField("verzendhuisnummer", max_length=20, blank=True)
    verzendpostcode = models.CharField(max_length=20, blank=True)
    verzendplaats = models.CharField(max_length=100, blank=True)
    verzendland = models.CharField(max_length=100, blank=True)
    factuur_gelijk = models.BooleanField("Factuuradres is gelijk aan verzendadres", default=True)
    factuuradres = models.TextField("factuurstraat en extra adresregel", blank=True)
    factuurhuisnummer = models.CharField("factuurhuisnummer", max_length=20, blank=True)
    factuurpostcode = models.CharField(max_length=20, blank=True)
    factuurplaats = models.CharField(max_length=100, blank=True)
    factuurland = models.CharField(max_length=100, blank=True)
    notities = models.TextField(blank=True)

    class Meta:
        ordering = ["naam", "pk"]
        verbose_name_plural = "klanten"

    @property
    def klantnummer(self):
        return f"K{self.pk:03d}" if self.pk is not None else ""

    def __str__(self):
        return self.naam


    def _adresregels(self, soort):
        straat, _, extra = getattr(self, f"{soort}adres").partition("\n")
        huisnummer = getattr(self, f"{soort}huisnummer")
        postcode = getattr(self, f"{soort}postcode")
        plaats = getattr(self, f"{soort}plaats")
        land = getattr(self, f"{soort}land")
        return [regel for regel in (
            " ".join(filter(None, (straat.strip(), huisnummer))),
            *extra.splitlines(),
            " ".join(filter(None, (postcode, plaats))),
            land,
        ) if regel]

    @property
    def verzendregels(self):
        return self._adresregels("verzend")

    @property
    def factuurregels(self):
        if self.factuur_gelijk:
            return self.verzendregels
        return self._adresregels("factuur")


class Opdracht(models.Model):
    class Status(models.TextChoices):
        OFFERTE = "offerte", "Offerte"
        OPENSTAAND = "openstaand", "Openstaande order"
        GEPLAND = "gepland", "Gepland"
        KLAAR_OM_TE_PRINTEN = "bezig", "Klaar om te printen"
        PRINTEN = "printen", "Printen"
        NABEWERKING = "nabewerking", "Nabewerken"
        GEREED = "gereed", "Gereed"
        TE_VERZENDEN = "te_verzenden", "Te verzenden"
        AF_TE_HALEN = "af_te_halen", "Af te halen"
        VERZONDEN = "verzonden", "Verzonden"
        GELEVERD = "geleverd", "Geleverd"
        AFGEHAALD = "afgehaald", "Afgehaald"
        GEANNULEERD = "geannuleerd", "Geannuleerd"

    STATUSGROEPEN = (
        ("Verkoop", (Status.OFFERTE, Status.OPENSTAAND, Status.GEPLAND, Status.GEANNULEERD)),
        ("Productie", (Status.KLAAR_OM_TE_PRINTEN, Status.PRINTEN, Status.NABEWERKING, Status.GEREED)),
        ("Verzending en afhalen", (Status.TE_VERZENDEN, Status.AF_TE_HALEN, Status.VERZONDEN,
                                   Status.GELEVERD, Status.AFGEHAALD)),
    )
    STATUSKEUZES = [(groep, [(status.value, status.label) for status in statussen])
                    for groep, statussen in STATUSGROEPEN]

    naam = models.CharField(max_length=160)
    ordernummer = models.CharField("offerte-/ordernummer", max_length=80, blank=True, editable=False)
    nummer_automatisch = models.BooleanField(default=False, editable=False)
    offerte_bij_akkoord = models.JSONField(default=dict, blank=True, editable=False)
    klant = models.ForeignKey(Klant, on_delete=models.PROTECT, null=True, blank=True, related_name="opdrachten")
    project_3mf = models.ForeignKey("Berekening3MF", verbose_name="3MF-project", on_delete=models.SET_NULL, null=True, blank=True)
    materiaalposities = models.JSONField(default=dict, blank=True, editable=False)
    printer = models.ForeignKey(Printer, on_delete=models.PROTECT, null=True, blank=True, related_name="opdrachten")
    datum = models.DateField()
    leverdatum = models.DateField(null=True, blank=True)
    vervoerder = models.CharField(max_length=100, blank=True)
    trackingcode = models.CharField("track-and-tracecode", max_length=160, blank=True)
    trackinglink = models.URLField("track-and-tracelink", blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OFFERTE)
    valuta = models.CharField(max_length=3, default="EUR", validators=[RegexValidator(r"^[A-Z]{3}$")])
    filament = models.ForeignKey(Filament, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="gepland filament")
    kleurplan = models.JSONField(default=list, blank=True, editable=False)
    materiaal_gram = models.PositiveIntegerField("geraamd filament (g)", null=True, blank=True)
    prijs_per_kg = models.DecimalField("inkoopprijs per kg", max_digits=9, decimal_places=2,
                                     null=True, blank=True, validators=[MinValueValidator(0)])
    printuren = models.DecimalField(max_digits=7, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    werkelijke_printuren = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
    )
    werkelijke_overige_kosten = models.DecimalField(
        max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
    )
    machine_uurtarief = models.DecimalField(max_digits=9, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    overige_kosten = models.DecimalField(max_digits=9, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    opslag = models.DecimalField("opslag op kostprijs (%)", max_digits=7, decimal_places=2,
                                 default=0, validators=[MinValueValidator(0)])
    verkoopprijs = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True,
                                      validators=[MinValueValidator(0)])
    notities = models.TextField(blank=True)

    class Meta:
        ordering = ["-datum", "-pk"]
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower("ordernummer"),
                condition=~models.Q(ordernummer=""),
                name="uniek_opdrachtnummer",
            ),
            models.UniqueConstraint(
                models.functions.Lower(models.functions.Substr("ordernummer", 5)),
                condition=models.Q(ordernummer__istartswith="OFF-") | models.Q(ordernummer__istartswith="ORD-"),
                name="uniek_opdrachtnummer_zonder_prefix",
            ),
        ]

    @property
    def tracktrace_url(self):
        klant = self.klant
        return volgurl(self.vervoerder, self.trackingcode, self.trackinglink,
                       klant.verzendpostcode if klant else "", klant.verzendland if klant else "")

    def __str__(self):
        return self.ordernummer or self.naam

    @property
    def weergavenaam(self):
        return f"{self.ordernummer} · {self.naam}" if self.ordernummer else self.naam

    @property
    def geraamde_hoofdmateriaalkosten(self):
        if self.materiaal_gram == 0:
            return Decimal("0.00")
        if self.materiaal_gram is None or self.prijs_per_kg is None:
            return None
        return (self.materiaal_gram * self.prijs_per_kg / 1000).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @property
    def geraamde_materiaalkosten(self):
        extra = list(self.extra_filamenten.all())
        if not extra:
            return self.geraamde_hoofdmateriaalkosten
        bedragen = [regel.kosten for regel in extra]
        if self.filament_id:
            bedragen.append(self.geraamde_hoofdmateriaalkosten)
        if any(bedrag is None for bedrag in bedragen):
            return None
        return sum(bedragen, Decimal("0.00"))

    @property
    def bijkomende_kosten(self):
        return Decimal(self.printuren * self.machine_uurtarief + self.overige_kosten).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )

    @property
    def geboekte_materiaalkosten(self):
        boekingen = list(self.verbruik.all())
        if boekingen and all(boeking.kosten is not None and boeking.valuta == self.valuta for boeking in boekingen):
            return sum(boeking.kosten for boeking in boekingen)
        return None

    @property
    def geraamde_kostprijs(self):
        materiaal = self.geraamde_materiaalkosten
        return materiaal + self.bijkomende_kosten if materiaal is not None else None

    @property
    def adviesprijs(self):
        kosten = self.geraamde_kostprijs
        if kosten is not None:
            return (kosten * (1 + self.opslag / 100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return None


class OpdrachtFilament(models.Model):
    opdracht = models.ForeignKey(Opdracht, on_delete=models.CASCADE, related_name="extra_filamenten")
    filament = models.ForeignKey(Filament, on_delete=models.PROTECT, related_name="opdrachtregels")
    gram = models.PositiveIntegerField(null=True, blank=True)
    prijs_per_kg = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["pk"]

    @property
    def kosten(self):
        if self.gram == 0:
            return Decimal("0.00")
        if self.gram is None or self.prijs_per_kg is None:
            return None
        return (self.gram * self.prijs_per_kg / 1000).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class Printpoging(models.Model):
    class Uitkomst(models.TextChoices):
        GESLAAGD = "geslaagd", "Geslaagd"
        MISLUKT = "mislukt", "Mislukt"

    opdracht = models.ForeignKey(Opdracht, on_delete=models.CASCADE, related_name="printpogingen")
    printer = models.ForeignKey(Printer, on_delete=models.PROTECT)
    datum = models.DateField()
    printuren = models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(0)])
    uurtarief = models.DecimalField(max_digits=9, decimal_places=2, validators=[MinValueValidator(0)])
    valuta = models.CharField(max_length=3)
    uitkomst = models.CharField(max_length=10, choices=Uitkomst.choices)
    notities = models.TextField(blank=True)

    class Meta:
        ordering = ["-datum", "-pk"]

    def __str__(self):
        return f"Printpoging {self.pk}"

    @property
    def machinekosten(self):
        return (self.printuren * self.uurtarief).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @property
    def kosten(self):
        boekingen = list(self.boekingen.all())
        if not boekingen or any(boeking.kosten is None or boeking.valuta != self.valuta for boeking in boekingen):
            return None
        return (self.printuren * self.uurtarief + sum(boeking.kosten for boeking in boekingen)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )


class Verbruik(models.Model):
    tijdstip = models.DateTimeField(auto_now_add=True)
    verplaatst_op = models.DateTimeField(null=True, editable=False)
    rol = models.ForeignKey(Rol, on_delete=models.SET_NULL, null=True, related_name="verbruik")
    filament = models.ForeignKey(Filament, on_delete=models.SET_NULL, null=True, editable=False)
    mislukte_print = models.BooleanField(default=False)
    rolnummer = models.PositiveBigIntegerField()
    filamentnaam = models.CharField(max_length=260)
    opdracht = models.ForeignKey(Opdracht, on_delete=models.PROTECT, null=True, blank=True, related_name="verbruik")
    printpoging = models.ForeignKey(Printpoging, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="boekingen")
    projectnaam = models.CharField(max_length=160, blank=True)
    gram = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    restgewicht_voor = models.PositiveIntegerField(null=True)
    restgewicht_na = models.PositiveIntegerField(null=True)
    kosten = models.DecimalField(max_digits=20, decimal_places=2, null=True)
    valuta = models.CharField(max_length=3, blank=True)
    boekingscode = models.UUIDField(unique=True, editable=False)

    class Meta:
        ordering = ["-tijdstip", "-pk"]

    def __str__(self):
        return f"{self.gram} g · Rol {self.rolnummer}"


class ProjectCategorie(models.Model):
    naam = models.CharField(max_length=100)
    sleutel = models.CharField(max_length=300, unique=True, editable=False)

    class Meta:
        ordering = ["naam", "pk"]

    def __str__(self):
        return self.naam


class Berekening3MF(models.Model):
    naam = models.CharField(max_length=160)
    categorieen = models.ManyToManyField(ProjectCategorie, blank=True, related_name="projecten")
    bestandsnaam = models.CharField(max_length=255)
    origineel = models.BinaryField()
    stl_bestandsnaam = models.CharField(max_length=255, blank=True)
    stl_origineel = models.BinaryField(default=bytes)
    stl_raming = models.JSONField(default=dict, blank=True)
    preview = models.BinaryField(default=bytes)
    sleuven = models.JSONField(default=list)
    berekening = models.JSONField(default=dict, blank=True)
    gearchiveerd = models.BooleanField(default=False)
    toegevoegd = models.DateTimeField(auto_now_add=True)
    bijgewerkt = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-bijgewerkt", "-pk"]

    def __str__(self):
        return self.naam


class AlgemeneInstellingen(models.Model):
    class Rolvoorkeur(models.TextChoices):
        OUDSTE = "oudste", "Oudste geopende rol eerst"
        KLEINSTE = "kleinste", "Kleinste restrol eerst"
        ROLNUMMER = "rolnummer", "Laagste rolnummer eerst"

    cfs_refresh_seconden = models.PositiveSmallIntegerField(
        "CFS-verversingsinterval (seconden)", default=2,
        validators=[MinValueValidator(1), MaxValueValidator(60)],
    )
    standaard_labelformaat = models.CharField(max_length=12, choices=KEUZES, default=STANDAARD)
    label_breedte_mm = models.PositiveSmallIntegerField(
        "eigen labelbreedte (mm)", null=True, blank=True,
        validators=[MinValueValidator(25), MaxValueValidator(150)],
    )
    label_hoogte_mm = models.PositiveSmallIntegerField(
        "eigen labelhoogte (mm)", null=True, blank=True,
        validators=[MinValueValidator(20), MaxValueValidator(150)],
    )
    rolvoorkeur = models.CharField(max_length=12, choices=Rolvoorkeur.choices, default=Rolvoorkeur.ROLNUMMER)

    overige_kosten = models.DecimalField(
        "standaard overige kosten", max_digits=9, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
    )
    opslag = models.DecimalField(
        "standaard opslag op kostprijs (%)", max_digits=7, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
    )
    valuta = models.CharField(
        "standaard valuta", max_length=3, default="EUR", validators=[RegexValidator(r"^[A-Z]{3}$")],
    )
    standaard_printer = models.ForeignKey(
        Printer, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="standaardprinter",
    )

    @classmethod
    def huidig(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)


class Opslaglocatie(models.Model):
    soort = models.CharField(max_length=8, choices=[("rooster", "Kast of rek"), ("los", "Losse opslag")],
                             default="rooster")
    naam = models.CharField(max_length=100, unique=True)
    locatiecode = models.CharField(
        "locatiecode", max_length=24, unique=True, null=True, blank=True,
        validators=[RegexValidator(r"\A[A-Z0-9]+\Z", "Gebruik alleen letters en cijfers.")],
        help_text="Bijvoorbeeld K03 of REK7. Laat leeg voor een automatisch nummer.",
    )
    rijen = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(50)])
    plaatsen_per_rij = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(50)],
    )

    class Meta:
        ordering = ["naam"]
        verbose_name = "opslaglocatie"

    def __str__(self):
        return self.naam


class Opslagplek(models.Model):
    locatie = models.ForeignKey(Opslaglocatie, on_delete=models.CASCADE, related_name="plekken")
    rij = models.PositiveSmallIntegerField()
    plaats = models.PositiveSmallIntegerField()
    rol = models.OneToOneField(Rol, on_delete=models.SET_NULL, null=True, blank=True, related_name="opslagplek")

    class Meta:
        ordering = ["rij", "plaats"]
        constraints = [
            models.UniqueConstraint(fields=["locatie", "rij", "plaats"], name="unieke_opslagplek"),
        ]

    @property
    def vaknummer(self):
        code = self.locatie.locatiecode or f"K{self.locatie_id:02d}"
        return f"{code}-R{self.rij:02d}-P{self.plaats:02d}"

    def __str__(self):
        return f"{self.locatie} · {self.vaknummer}"


class OpdrachtNummerReeks(models.Model):
    reeks = models.CharField(max_length=10, primary_key=True)
    laatst = models.PositiveSmallIntegerField(default=0)


class Printerpositie(models.Model):
    printer = models.ForeignKey(Printer, on_delete=models.CASCADE, related_name="posities")
    naam = models.CharField(max_length=60)
    cfs_box = models.PositiveSmallIntegerField("CFS-box-ID", null=True, blank=True, validators=[MaxValueValidator(255)])
    cfs_sleuf = models.PositiveSmallIntegerField(
        "CFS-sleuf", null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(4)],
    )
    externe_spoel = models.BooleanField("Externe spoelhouder", default=False)
    rol = models.OneToOneField(Rol, on_delete=models.SET_NULL, null=True, blank=True, related_name="printerpositie")

    class Meta:
        ordering = ["naam", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["printer"], condition=models.Q(externe_spoel=True),
                                    name="unieke_externe_spoel_per_printer"),
            models.CheckConstraint(
                condition=models.Q(externe_spoel=False) | models.Q(cfs_box__isnull=True, cfs_sleuf__isnull=True),
                name="externe_spoel_zonder_cfs",
            ),
            models.UniqueConstraint(fields=["printer", "naam"], name="unieke_printerpositie"),
            models.UniqueConstraint(fields=["printer", "cfs_box", "cfs_sleuf"], name="unieke_cfs_printerpositie"),
        ]

    @property
    def cfs_code(self):
        if self.cfs_box is not None and self.cfs_sleuf is not None:
            return f"CFS{self.cfs_box:02d}-S{self.cfs_sleuf:02d}"
        return ""

    def __str__(self):
        return f"{self.printer} · {self.naam}"


class VasteRolreservering(models.Model):
    opdracht = models.ForeignKey(Opdracht, on_delete=models.CASCADE, related_name="vaste_rollen")
    filament = models.ForeignKey(Filament, on_delete=models.CASCADE)
    rol = models.ForeignKey(Rol, on_delete=models.SET_NULL, null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["opdracht", "filament"], name="vaste_rol_per_opdrachtkleur")]

    def __str__(self):
        return f"{self.opdracht} · {self.filament}"


class Voorraadfilter(models.Model):
    gebruiker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    naam = models.CharField(max_length=60)
    parameters = models.JSONField(default=dict)

    class Meta:
        ordering = ["naam"]
        constraints = [models.UniqueConstraint(fields=["gebruiker", "naam"], name="voorraadfilter_naam_per_gebruiker")]


class Spoeltype(models.Model):
    naam = models.CharField(max_length=80, unique=True)
    leeggewicht_gram = models.PositiveIntegerField("leeggewicht (g)")

    class Meta:
        ordering = ["naam"]

    def __str__(self):
        return f"{self.naam} · {self.leeggewicht_gram} g"


class GeimporteerdeRol(models.Model):
    bron = models.CharField(max_length=60)
    extern_nummer = models.CharField(max_length=80)
    bronlocatie = models.CharField(max_length=120, blank=True)
    rol = models.OneToOneField(Rol, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["bron", "extern_nummer"], name="uniek_geimporteerd_rolnummer")]


class CFSMonitor(models.Model):
    printer = models.OneToOneField(Printer, on_delete=models.CASCADE)
    bijgewerkt = models.DateTimeField()
    status = models.JSONField(default=dict)
    meting = models.JSONField(default=dict)


class CFSPrintmeting(models.Model):
    printer = models.ForeignKey(Printer, on_delete=models.CASCADE)
    opgeslagen = models.DateTimeField(auto_now_add=True)
    gegevens = models.JSONField()
    geboekt_op = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-opgeslagen", "-pk"]


class Factuur(models.Model):
    opdracht = models.OneToOneField(Opdracht, on_delete=models.PROTECT, related_name="factuur")
    uitgereikt_op = models.DateField()
    gegevens = models.JSONField()
    betaald_op = models.DateField(null=True, blank=True)

    @property
    def nummer(self):
        return f"FAC-{self.uitgereikt_op:%Y}-{self.pk:05d}"

    def __str__(self):
        return self.nummer
