"""(0.695) A material's technical sheet (docs/ARQSYNTH_AUTOFINISHING.md §4.8, the request's §4): what the architect
knows of it — generic or a product, its maker and reference, its unit and unit price, its yield, its classes
(moisture, abrasion, slip, fire), its acoustic and thermal data, how it is laid and kept, where the figures come
from. Each field is either given or not defined: nothing is ever filled in by the program, and a figure that is
not given gives no quantity and no cost («not known»), never a guess.

Kept beside the material in the IFC (IfcMaterial, property set ArqSynth_FichaTecnica: a field not defined is not
written). Its density and thermal conductivity stay where they were (IFC4's Pset_MaterialCommon and
Pset_MaterialThermal, the material's own fields).

Plain data: a sheet is a tuple of (field, value) pairs, sorted — so that a material (a frozen MaterialSpec) can
carry it and two sheets compare."""

from dataclasses import dataclass

PSET = "ArqSynth_FichaTecnica"

KINDS = ("generico", "produto")
UNITS = ("m2", "m", "un", "kg", "l")
YIELDS = ("m2_l", "m2_kg", "kg_m2", "l_m2")         # m² per litre, m² per kg, kg per m², litres per m²
MOST_TEXT = 400


@dataclass(frozen=True)
class Field:
    key: str
    prop: str                   # its name in the property set
    kind: str                   # "text" | "number" | "integer" | "choice"
    name_pt: str
    name_en: str
    choices: tuple = ()
    unit: str = ""              # shown beside a number


FIELDS = (
    Field("kind", "Especificacao", "choice", "Especificação", "Specification", KINDS),
    Field("code", "Codigo", "text", "Código", "Code"),
    Field("manufacturer", "Fabricante", "text", "Fabricante", "Manufacturer"),
    Field("reference", "Referencia", "text", "Referência comercial", "Commercial reference"),
    Field("description", "Descricao", "text", "Descrição técnica", "Technical description"),
    Field("unit", "Unidade", "choice", "Unidade de medição", "Unit of measurement", UNITS),
    Field("price", "PrecoUnitario", "number", "Preço unitário (por unidade de medição)",
          "Unit price (per unit of measurement)"),
    Field("yield", "Rendimento", "number", "Rendimento", "Yield"),
    Field("yield_unit", "RendimentoUnidade", "choice", "Unidade do rendimento", "Yield's unit", YIELDS),
    Field("coats", "Demaos", "integer", "Demãos", "Coats"),
    Field("moisture", "ResistenciaHumidade", "text", "Resistência à humidade", "Moisture resistance"),
    Field("abrasion", "ResistenciaAbrasao", "text", "Resistência à abrasão", "Abrasion resistance"),
    Field("slip", "Antiderrapante", "text", "Resistência ao escorregamento", "Slip resistance"),
    Field("fire", "ReacaoFogo", "text", "Reação ao fogo", "Reaction to fire"),
    Field("acoustic", "Acustica", "text", "Características acústicas", "Acoustic data"),
    Field("thermal_resistance", "ResistenciaTermica", "number", "Resistência térmica", "Thermal resistance",
          unit="m²·K/W"),
    Field("installation", "Instalacao", "text", "Condições de instalação", "Installation"),
    Field("maintenance", "Manutencao", "text", "Condições de manutenção", "Maintenance"),
    Field("documentation", "Documentacao", "text", "Documentação técnica", "Technical documents"),
    Field("source", "Fonte", "text", "Fonte das propriedades", "Source of the data"),
)
BY_KEY = {f.key: f for f in FIELDS}
BY_PROP = {f.prop: f for f in FIELDS}


class SheetError(ValueError):
    """A field that cannot be taken: (field key, what is wrong — a code)."""

    def __init__(self, key, code):
        super().__init__("{}: {}".format(key, code))
        self.key, self.code = key, code


def clean(values):
    """A sheet (sorted (field, value) pairs) from {field key: value}: a value of None or "" is not defined and
    left out. Raises SheetError for an unknown field, a choice not offered, a number that is not one or is under
    zero, a text too long."""
    out = {}
    for key, value in (values or {}).items():
        f = BY_KEY.get(key)
        if f is None:
            raise SheetError(key, "unknown")
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        if f.kind == "choice":
            if value not in f.choices:
                raise SheetError(key, "choice")
            out[key] = value
        elif f.kind in ("number", "integer"):
            try:
                number = float(str(value).replace(",", ".")) if isinstance(value, str) else float(value)
            except (TypeError, ValueError):
                raise SheetError(key, "number") from None
            if number != number or number < 0.0 or (f.kind == "integer" and number != int(number)):
                raise SheetError(key, "number")
            if key in ("yield", "coats") and number <= 0.0:
                raise SheetError(key, "number")
            out[key] = int(number) if f.kind == "integer" else number
        else:
            text = " ".join(str(value).split())
            if len(text) > MOST_TEXT:
                raise SheetError(key, "long")
            out[key] = text
    return tuple(sorted(out.items()))


def as_dict(sheet):
    return dict(sheet or ())


def to_props(sheet):
    """{property name: value} for the property set — every field, the ones not defined as None (taken away)."""
    given = as_dict(sheet)
    return {f.prop: given.get(f.key) for f in FIELDS}


def from_props(props):
    """The sheet kept in a property set (what does not read is left out, never guessed)."""
    values = {}
    for prop, value in (props or {}).items():
        f = BY_PROP.get(prop)
        if f is None or value is None:
            continue
        values[f.key] = value
    out = []
    for key, value in values.items():
        try:
            out += list(clean({key: value}))
        except SheetError:
            continue
    return tuple(sorted(out))


def missing(sheet, keys=("kind", "unit", "price", "source")):
    """The fields of `keys` not defined (what a check says is missing for a quantity or a cost)."""
    given = as_dict(sheet)
    return [k for k in keys if k not in given]


# ---------------------------------------------------------------- what a sheet gives a quantity

def consumption(sheet, area):
    """(amount, unit, coats) a covered `area` (m²) takes of the material by its yield — the coats the sheet says
    (one when it says none: the amount is then for one coat) —, or None when the yield is not defined."""
    given = as_dict(sheet)
    rate, unit = given.get("yield"), given.get("yield_unit")
    if not rate or unit not in YIELDS or area is None:
        return None
    coats = int(given.get("coats") or 1)
    if unit == "m2_l":
        return area * coats / rate, "l", coats
    if unit == "m2_kg":
        return area * coats / rate, "kg", coats
    if unit == "kg_m2":
        return area * coats * rate, "kg", coats
    return area * coats * rate, "l", coats


def cost(sheet, quantities):
    """{"cost", "amount", "unit", "missing"}: the unit price times the quantity in the sheet's unit, taken from
    `quantities` ({unit: amount} — what the finish is measured in: m² to buy, m of skirting, pieces, kg or l
    consumed). When it cannot be told, cost None and missing the reason: "price" (no unit price), "unit" (no
    unit), "amount" (the quantity in that unit is not known)."""
    given = as_dict(sheet)
    unit = given.get("unit")
    out = {"cost": None, "amount": None, "unit": unit, "missing": None}
    if "price" not in given:
        out["missing"] = "price"
    elif unit is None:
        out["missing"] = "unit"
    elif (quantities or {}).get(unit) is None:
        out["missing"] = "amount"
    else:
        out["amount"] = float(quantities[unit])
        out["cost"] = float(given["price"]) * out["amount"]
    return out
