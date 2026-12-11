from datetime import date
from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory
from pillow_heif import register_heif_opener
from .tracktrace import controleer_link
from .models import Aankoop, Aankoopregel, Filament, Leverancier, Printer, Proefprint, Proefprintfoto, Rol

from .models import Spoeltype


class HexkleurInvoer(forms.TextInput):
    template_name = "widgets/hexkleur.html"


class BarcodeInvoer(forms.TextInput):
    template_name = "widgets/barcode.html"


class FilamentForm(forms.ModelForm):
    eigen_velden = forms.CharField(
        required=False, max_length=4000, widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Eén veld per regel. Gebruik bijvoorbeeld Droogtemperatuur: 50 °C.",
    )
    suggestievelden = ("merk", "materiaal", "productlijn", "kleur", "diameter")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["eigen_velden"] = "\n".join(f"{naam}:{waarde}" for naam, waarde in self.instance.eigen_velden.items())
        fotos = Proefprintfoto.objects.filter(proefprint__filament_id=self.instance.pk).select_related("proefprint").defer("afbeelding")
        self.bannerfotos = list(fotos)
        self.fields["bannerfoto"].queryset = fotos
        self.fields["bannerfoto"].empty_label = "Automatisch (nieuwste proefprint met foto)"
        self.fields["bannerfoto"].label = "Foto voor de kleurbanner"
        if not self.bannerfotos:
            for veld in ("bannerfoto", "banner_x", "banner_y", "banner_zoom"):
                self.fields.pop(veld)

        elif self.is_bound:
            for veld in ("bannerfoto", "banner_x", "banner_y", "banner_zoom"):
                if self.add_prefix(veld) not in self.data:
                    self.fields.pop(veld)

        keuzes = {veld: {} for veld in self.suggestievelden}
        waarden = Filament.objects.order_by().values_list(*self.suggestievelden).distinct()
        for rij in waarden:
            for veld, waarde in zip(self.suggestievelden, rij):
                tekst = str(waarde).strip()
                if tekst:
                    keuzes[veld].setdefault(tekst.casefold(), tekst)

        self.suggesties = {}
        for veld, opties in keuzes.items():
            if opties:
                lijst_id = f"suggesties-{veld}"
                self.fields[veld].widget.attrs["list"] = lijst_id
                self.suggesties[lijst_id] = sorted(opties.values(), key=str.casefold)

    def clean_barcode(self):
        barcode = self.cleaned_data["barcode"]
        return barcode.upper() if barcode else None

    def clean_eigen_velden(self):
        velden = {}
        gebruikt = set()
        for regel in self.cleaned_data["eigen_velden"].splitlines():
            if not regel.strip():
                continue
            naam, scheiding, waarde = (deel.strip() for deel in regel.partition(":"))
            if not scheiding or not naam or not waarde or naam.casefold() in gebruikt:
                raise forms.ValidationError("Gebruik per regel één unieke veldnaam en een waarde, gescheiden door een dubbele punt.")
            gebruikt.add(naam.casefold())
            velden[naam] = waarde
        return velden

    def save(self, commit=True):
        self.instance.eigen_velden = self.cleaned_data["eigen_velden"]
        return super().save(commit=commit)

    def clean_hexkleur(self):
        invoer = self.cleaned_data["hexkleur"]
        return ", ".join(kleur.strip().upper() for kleur in invoer.split(","))

    class Meta:
        model = Filament
        fields = "__all__"
        labels = {"hexkleur": "HEX-kleuren", "barcode": "EAN / barcode", "banner_x": "Horizontale positie",
                  "banner_y": "Verticale positie", "banner_zoom": "Zoom (%)"}
        widgets = {
            "hexkleur": HexkleurInvoer(attrs={"placeholder": "#FF6600, #0044CC", "spellcheck": "false"}),
            "barcode": BarcodeInvoer(attrs={"autocomplete": "off"}),
            "banner_x": forms.NumberInput(attrs={"type": "range", "min": 0, "max": 100}),
            "banner_y": forms.NumberInput(attrs={"type": "range", "min": 0, "max": 100}),
            "banner_zoom": forms.NumberInput(attrs={"type": "range", "min": 100, "max": 300}),
        }
        help_texts = {
            "hexkleur": "Kies kleuren of typ HEX-codes met komma’s ertussen, bijvoorbeeld #FF6600, #0044CC.",
            "barcode": "Typ of scan de barcode op de verpakking, bijvoorbeeld een EAN.",
            "sku": "Artikelnummer van het filament, bijvoorbeeld de SKU van de fabrikant.",
        }


class LeverancierForm(forms.ModelForm):
    class Meta:
        model = Leverancier
        fields = "__all__"


class RolForm(forms.ModelForm):
    spoeltype = forms.ModelChoiceField(
        queryset=Spoeltype.objects.all(), required=False, label="Leeggewicht overnemen van",
        help_text="Kies een spoeltype om het leeggewicht over te nemen. Laat leeg om je eigen waarde te gebruiken.",
    )
    brutogewicht_gram = forms.IntegerField(
        label="Gemeten gewicht inclusief spoel (g)", required=False, min_value=0, max_value=2147483647,
        help_text="Vul dit samen met het leeggewicht in om het netto restgewicht te berekenen.",
    )
    field_order = ["op", "verzegeld", "gearchiveerd", "batch", "geopend_op", "spoeltype", "leeggewicht_gram", "brutogewicht_gram", "restgewicht_gram", "alleen_hexkleur"]

    class Meta:
        model = Rol
        fields = ["op", "verzegeld", "gearchiveerd", "batch", "geopend_op", "leeggewicht_gram", "restgewicht_gram", "alleen_hexkleur"]
        widgets = {"geopend_op": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})}
        labels = {"op": "Rol is leeg", "restgewicht_gram": "Netto restgewicht (g)"}
        help_texts = {
            "op": "Vink aan als er geen bruikbaar filament meer op de rol zit.",
            "verzegeld": "Vink aan zolang de verpakking ongeopend is. Een nieuwe verbruiksboeking opent de rol.",
            "gearchiveerd": "Verbergt de rol uit de beschikbare voorraad en bewaart de geschiedenis.",
            "batch": "Het lot- of batchnummer op de spoel of verpakking. Laat leeg als het onbekend is.",
            "restgewicht_gram": "Vul alleen het gewicht van het filament in. Bij een brutometing wordt dit berekend.",
        }

    def clean(self):
        gegevens = super().clean()
        bruto = gegevens.get("brutogewicht_gram")
        leeg = gegevens.get("leeggewicht_gram")
        spoeltype = gegevens.get("spoeltype")
        if spoeltype and "leeggewicht_gram" in gegevens:
            leeg = gegevens["leeggewicht_gram"] = spoeltype.leeggewicht_gram
        if bruto is not None and "leeggewicht_gram" in gegevens:
            if leeg is None:
                self.add_error("leeggewicht_gram", "Vul in hoeveel de lege spoel weegt.")
            elif bruto < leeg:
                self.add_error("brutogewicht_gram", "Het gemeten gewicht is lager dan het leeggewicht.")
            else:
                gegevens["restgewicht_gram"] = bruto - leeg
                gegevens["op"] = bruto == leeg
        if gegevens.get("gearchiveerd") and not gegevens.get("op"):
            self.add_error("gearchiveerd", "Markeer de rol eerst als leeg.")
        if gegevens.get("verzegeld") and (gegevens.get("geopend_op") or gegevens.get("op")):
            self.add_error("verzegeld", "Een geopende of lege rol kan niet verzegeld zijn.")
        return gegevens


class RollenBewerkenForm(forms.Form):
    rollen = forms.ModelMultipleChoiceField(queryset=Rol.objects.select_related("filament").select_for_update())
    status = forms.ChoiceField(
        required=False, label="Voorraadstatus",
        choices=[("", "Ongewijzigd"), ("voorraad", "Op voorraad"), ("op", "Leeg")],
    )
    restgewicht_gram = forms.IntegerField(required=False, min_value=0, max_value=2147483647, label="Restgewicht (g)")
    batch = forms.CharField(required=False, max_length=80, label="Batch")

    def clean_rollen(self):
        rollen = self.cleaned_data["rollen"]
        if len(rollen) > 50:
            raise forms.ValidationError("Selecteer maximaal 50 rollen tegelijk.")
        return rollen

    def clean(self):
        gegevens = super().clean()
        if not self.errors and not (gegevens["status"] or gegevens["batch"] or gegevens["restgewicht_gram"] is not None):
            raise forms.ValidationError("Vul minstens één wijziging in.")
        return gegevens

    def wijzigingen(self):
        gegevens = self.cleaned_data
        wijzigingen = {}
        if gegevens["status"]:
            wijzigingen["op"] = gegevens["status"] == "op"
        if gegevens["restgewicht_gram"] is not None:
            wijzigingen["restgewicht_gram"] = gegevens["restgewicht_gram"]
        if gegevens["batch"]:
            wijzigingen["batch"] = gegevens["batch"]
        if self.cleaned_data["status"] == "voorraad":
            wijzigingen["gearchiveerd"] = False
        elif self.cleaned_data["status"] == "op":
            wijzigingen["verzegeld"] = False
        return wijzigingen


class MeerdereAfbeeldingen(forms.ClearableFileInput):
    allow_multiple_selected = True


register_heif_opener(thumbnails=False)


class ProefprintAfbeeldingen(forms.ImageField):
    def clean(self, data, initial=None):
        bestanden = data or []
        if len(bestanden) > 10:
            raise forms.ValidationError("Upload maximaal 10 afbeeldingen tegelijk.")
        afbeeldingen = []
        for bestand in bestanden:
            if bestand.size > 10_000_000:
                raise forms.ValidationError("Elke afbeelding mag maximaal 10 MB zijn.")
            afbeelding = super().clean(bestand, initial)
            if afbeelding.image.format not in {"JPEG", "PNG", "WEBP", "HEIF"}:
                raise forms.ValidationError("Kies een JPEG-, PNG-, WebP- of HEIC/HEIF-afbeelding.")
            afbeeldingen.append(afbeelding)
        return afbeeldingen


class ProefprintKleurForm(forms.Form):
    kleur = forms.ModelChoiceField(
        queryset=Filament.objects.order_by("kleur", "merk", "pk"), label="Filamentkleur",
    )


class ProefprintForm(forms.ModelForm):
    printer = forms.ChoiceField(required=False)
    afbeelding = ProefprintAfbeeldingen(
        required=False, label="Afbeeldingen",
        widget=MeerdereAfbeeldingen(attrs={"accept": "image/*,.heic,.heif"}),
        help_text="Kies maximaal 10 JPEG-, PNG-, WebP- of HEIC/HEIF-bestanden van maximaal 10 MB per bestand.",
    )
    verwijder_fotos = forms.ModelMultipleChoiceField(
        queryset=Proefprintfoto.objects.none(), required=False,
        label="Verwijder geselecteerde foto’s", widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        printernamen = list(Printer.objects.values_list("naam", flat=True))
        if self.instance.printer and self.instance.printer not in printernamen:
            printernamen.append(self.instance.printer)
        self.fields["printer"].choices = [("", "Geen printer"), *((naam, naam) for naam in printernamen)]
        fotos = self.instance.fotos.defer("afbeelding") if self.instance.pk else Proefprintfoto.objects.none()
        self.fotos = list(fotos)
        if self.fotos:
            self.fields["verwijder_fotos"].queryset = fotos.select_related("proefprint")
        else:
            self.fields.pop("verwijder_fotos")

    class Meta:
        model = Proefprint
        fields = ["bewaarplek", "datum", "printer", "instellingen", "notities"]
        widgets = {"datum": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class FinancieelfilterForm(forms.Form):
    jaar = forms.ChoiceField(required=False)
    leverancier = forms.ModelChoiceField(queryset=Leverancier.objects.all(), required=False, empty_label="Alle leveranciers")
    materiaal = forms.ChoiceField(required=False)
    kleur = forms.ChoiceField(required=False)
    variant = forms.ModelChoiceField(queryset=Filament.objects.all(), required=False, empty_label="Alle varianten", label="Filamentvariant")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        jaren = [datum.year for datum in Aankoop.objects.dates("datum", "year", order="DESC")]
        self.fields["jaar"].choices = [("", "Alle jaren"), *((jaar, jaar) for jaar in jaren)]
        for veld, label in (("materiaal", "Alle materialen"), ("kleur", "Alle kleuren")):
            waarden = Filament.objects.order_by(veld).values_list(veld, flat=True).distinct()
            self.fields[veld].choices = [("", label), *((waarde, waarde) for waarde in waarden if waarde)]


class AankoopForm(forms.ModelForm):
    nieuwe_leverancier = forms.CharField(max_length=120, required=False)
    webshop = forms.URLField(required=False, label="Webshop nieuwe leverancier")
    datum = forms.DateField(initial=date.today, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vervoerder"].widget.attrs["list"] = "tracktrace-vervoerders"
        self.fields["leverancier"].required = False
        self.fields["leverancier"].empty_label = "Nieuwe leverancier invoeren"

    def clean(self):
        gegevens = super().clean()
        leverancier = gegevens.get("leverancier")
        nieuw = gegevens.get("nieuwe_leverancier")
        if bool(leverancier) == bool(nieuw):
            self.add_error("leverancier", "Kies een leverancier of vul de naam van een nieuwe leverancier in.")
        if gegevens.get("webshop") and not nieuw:
            self.add_error("webshop", "Vul ook de naam van de nieuwe leverancier in.")
        if gegevens.get("korting") is not None and gegevens.get("kortingspercentage") is not None:
            self.add_error("kortingspercentage", "Vul een vast kortingsbedrag of een percentage in.")
        return gegevens

    def clean_trackinglink(self):
        return controleer_link(self.cleaned_data["trackinglink"])

    class Meta:
        model = Aankoop
        fields = ["leverancier", "nieuwe_leverancier", "webshop", "datum", "verwachte_leverdatum",
                  "bestelnummer", "vervoerder", "trackingcode", "trackingpostcode", "trackinglink", "valuta", "verzending", "korting", "kortingspercentage", "factuurlink", "opdracht"]
        labels = {"korting": "Vast kortingsbedrag"}
        help_texts = {
            "trackingpostcode": "Voor de directe PostNL-link.",
            "trackinglink": "Optioneel. Een eigen link krijgt voorrang.",
            "korting": "In de valuta van de aankoop. Laat leeg als je een percentage gebruikt.",
            "kortingspercentage": "Berekend over het filamentbedrag vóór verzending.",
        }
        widgets = {"verwachte_leverdatum": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class AankoopregelForm(forms.ModelForm):
    barcode = forms.CharField(max_length=80, required=False, label="Barcode scannen",
                              help_text="Een bekende barcode selecteert de kleur. Koppel een nieuwe barcode vanaf de status Binnen.",
                              widget=BarcodeInvoer(attrs={"autocomplete": "off"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["filament"].required = False

    def clean(self):
        data = super().clean()
        barcode = data.get("barcode", "").upper()
        gekozen = data.get("filament")
        bekend = Filament.objects.filter(barcode__iexact=barcode).first() if barcode else None
        if bekend and gekozen and bekend.pk != gekozen.pk:
            self.add_error("barcode", "Deze barcode hoort bij een andere kleur.")
        elif bekend:
            data["filament"] = bekend
        elif not gekozen and "filament" not in self.errors:
            self.add_error("filament", "Selecteer een kleur of scan een bekende barcode.")
        elif barcode and gekozen:
            if gekozen.barcode:
                self.add_error("barcode", "Deze kleur heeft al een andere barcode.")
            elif not data.get("binnen"):
                self.add_error("barcode", "Koppel een nieuwe barcode bij ontvangst van de rollen.")
            else:
                data["nieuwe_barcode"] = barcode
        return data

    aantal = forms.IntegerField(min_value=1, max_value=200)
    binnen = forms.TypedChoiceField(
        label="Ontvangststatus", choices=[("True", "Binnen"), ("False", "Besteld")],
        coerce=lambda waarde: waarde == "True", empty_value=None, required=False,
        help_text="Kies Besteld voor rollen onderweg en Binnen zodra je ze hebt ontvangen.",
    )

    def clean_binnen(self):
        binnen = self.cleaned_data["binnen"]
        if binnen is None:
            return self.instance.binnen
        if not binnen and self.instance.pk and self.instance.binnen and Rol.objects.filter(
            aankoopregel=self.instance, verbruik__isnull=False,
        ).exists():
            raise forms.ValidationError("Op minstens één rol uit deze regel is al verbruik geboekt.")
        return binnen

    class Meta:
        model = Aankoopregel
        fields = ["filament", "aantal", "gewicht_gram", "prijs_per_rol", "binnen"]


class AankoopregelsFormSet(BaseInlineFormSet):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            aantal = self.get_queryset().count()
            self.max_num = max(self.max_num, aantal)
            self.absolute_max = max(self.absolute_max, aantal + self.extra)

    def clean(self):
        super().clean()
        per_code = {}
        per_kleur = {}
        for regel in self.forms:
            data = regel.cleaned_data
            code = data.get("nieuwe_barcode")
            if not code or data.get("DELETE"):
                continue
            kleur = data["filament"].pk
            if per_code.get(code, kleur) != kleur or per_kleur.get(kleur, code) != code:
                raise forms.ValidationError("Elke nieuwe barcode moet bij precies één kleur horen.")
            per_code[code] = kleur
            per_kleur[kleur] = code

        if self.instance.pk:
            bestaande_ids = set(self.get_queryset().values_list("pk", flat=True))
            ingediende_ids = [formulier.instance.pk for formulier in self.initial_forms]
            if len(ingediende_ids) != len(bestaande_ids) or set(ingediende_ids) != bestaande_ids:
                raise forms.ValidationError("De aankoopregels zijn gewijzigd. Open het bewerkingsscherm opnieuw.")


Regels = inlineformset_factory(
    Aankoop, Aankoopregel, form=AankoopregelForm, formset=AankoopregelsFormSet, extra=0, min_num=1,
    validate_min=True, max_num=25, validate_max=True, can_delete=True,
)
