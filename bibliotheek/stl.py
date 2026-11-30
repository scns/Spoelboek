from decimal import Decimal, ROUND_CEILING
from math import isfinite


def materiaalraming(upload, dichtheid, vulling, aantal):
    import trimesh

    try:
        model = trimesh.load_mesh(upload, file_type="stl", process=True)
        if not model.is_watertight or not model.is_winding_consistent:
            raise ValueError
        volume = float(model.volume)
        if not isfinite(volume) or volume == 0:
            raise ValueError
    except (ValueError, TypeError, IndexError, OverflowError, ArithmeticError) as fout:
        raise ValueError("Gebruik een gesloten STL-model met consistent georiënteerde vlakken.") from fout

    cm3 = Decimal(str(abs(volume))) / 1000
    gram = (cm3 * dichtheid * vulling * aantal / 100).to_integral_value(rounding=ROUND_CEILING)
    if gram > 2147483647:
        raise ValueError("De raming is te groot. Controleer de schaal van het STL-bestand.")
    return cm3, int(gram)
