# Afmetingen zijn de afdrukbreedte en -hoogte in millimeters.
PRESETS = {
    "dymo54x25": (54, 25, "DYMO LabelWriter · 54 × 25 mm"),
    "dymo57x32": (57, 32, "DYMO LabelWriter · 57 × 32 mm"),
    "dymo89x36": (89, 36, "DYMO LabelWriter · 89 × 36 mm"),
    "60x30": (60, 30, "60 × 30 mm"),
    "50x25": (50, 25, "50 × 25 mm"),
    "a4": (63, 34, "A4 · 3 × 8 etiketten van 63 × 34 mm"),
}
STANDAARD = "60x30"
KEUZES = [(code, formaat[2]) for code, formaat in PRESETS.items()] + [("eigen", "Eigen afmetingen")]
