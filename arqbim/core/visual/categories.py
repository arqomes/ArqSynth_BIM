"""(0.713) The categories a component is documented under (pedido §4) — one universal engine, a profile a category:
how a piece is recognised (its IFC class, the program's own stamp «Elemento», words in its name or its type's), its
code's prefix (§13), which of its measures are dimensioned in its views (§10), whether its left and right are told
apart for fabrication (§12), the views its ficha has (§8).

The profiles are data: a category is not code of its own. A piece no profile takes is «outro» (OUT): it is still
documented, by its geometry and its properties."""

import re
from dataclasses import dataclass

# what the views of a ficha may be (§8): perspective (axonometric, hidden lines), shaded picture, plan, front
# elevation, side elevation, location plan
VIEWS = ("iso", "image", "plan", "front", "side", "location",
         "joinery",                 # (0.715) a door's / window's elevation drawn from its design, seen from outside
         "shop")                    # (0.717) a steel piece as cut — the shop drawing of its mark (steel_drawings)
# what a category's plan / elevation dimensions may be (§10)
DIMS = ("overall", "chain", "cutouts", "thickness", "install_height", "height",
        "fronts",                   # (0.714) a cabinet's doors and drawers, in chains on its front elevation
        "path",                     # (0.717) a railing's runs along its path, in plan
        "posts")                    # (0.717) a railing's posts in a chain on its elevation, its height over its foot


@dataclass(frozen=True)
class Category:
    key: str
    prefix: str
    names: tuple                    # (singular pt, en)
    plural: tuple                   # (plural pt, en) — a map's title
    classes: tuple = ()             # IFC classes it takes (any predefined type)
    stamps: tuple = ()              # the program's «Elemento» values it takes
    predefined: tuple = ()          # (class, PredefinedType) it takes
    words: str = ""                 # a regular expression on the name / type / object type
    dims: tuple = ("overall", "height")
    handed: bool = True             # its left and right differ for fabrication (mirrored pieces not joined)
    views: tuple = ("iso", "image", "plan", "front", "location")


CATEGORIES = (
    Category("bancada", "BC", ("Bancada", "Worktop"), ("Bancadas", "Worktops"),
             stamps=("worktop",), predefined=(("IfcSystemFurnitureElement", "WORKSURFACE"),),
             words=r"bancad|tampo|countertop|worktop|vanity",
             dims=("overall", "chain", "cutouts", "thickness", "install_height")),
    Category("armario", "ARM", ("Armário", "Cabinet"), ("Armários", "Cabinets"),
             stamps=("cabinet",), words=r"arm[aá]rio|m[oó]vel (inferior|superior)|roupeiro|coluna|cabinet|wardrobe",
             dims=("overall", "height", "install_height", "fronts")),
    Category("porta", "P", ("Porta", "Door"), ("Portas", "Doors"), classes=("IfcDoor",),
             dims=("overall", "height"), views=("iso", "image", "joinery", "plan", "location")),
    Category("janela", "J", ("Janela", "Window"), ("Janelas", "Windows"), classes=("IfcWindow",),
             dims=("overall", "height", "install_height"), views=("iso", "image", "joinery", "plan", "location")),
    Category("sanitario", "SAN", ("Equipamento sanitário", "Sanitary fixture"),
             ("Equipamentos sanitários", "Sanitary fixtures"), classes=("IfcSanitaryTerminal",),
             dims=("overall", "height"), handed=False),
    Category("equipamento", "EQ", ("Equipamento", "Equipment"), ("Equipamentos", "Equipment"),
             classes=("IfcElectricAppliance", "IfcBurner", "IfcFlowTerminal", "IfcUnitaryEquipment",
                      "IfcAirTerminal", "IfcElectricDistributionBoard", "IfcTank", "IfcPump", "IfcDistributionChamberElement",
                      "IfcCommunicationsAppliance", "IfcSolarDevice", "IfcTransformer", "IfcElectricFlowStorageDevice",
                      "IfcFlowMeter"),
             dims=("overall", "height", "install_height"), handed=False),
    Category("luminaria", "LUM", ("Luminária", "Light fixture"), ("Luminárias", "Light fixtures"),
             classes=("IfcLightFixture", "IfcLamp"), dims=("overall", "height", "install_height"), handed=False),
    Category("espelho", "ESP", ("Espelho", "Mirror"), ("Espelhos", "Mirrors"), words=r"espelho|mirror",
             dims=("overall", "thickness", "install_height"), handed=False),
    Category("vidro", "VD", ("Vidro", "Glass"), ("Vidros", "Glass"), words=r"\bvidro|\bglass|envidra",
             dims=("overall", "thickness"), handed=False),
    Category("guarda", "GD", ("Guarda", "Guardrail"), ("Guardas", "Guardrails"),
             predefined=(("IfcRailing", "GUARDRAIL"), ("IfcRailing", "BALUSTRADE")), stamps=("railing",),
             dims=("path", "posts")),
    Category("corrimao", "CR", ("Corrimão", "Handrail"), ("Corrimãos", "Handrails"),
             predefined=(("IfcRailing", "HANDRAIL"),), words=r"corrim[aã]o|handrail", dims=("path", "posts")),
    Category("escada", "ESC", ("Escada", "Stair"), ("Escadas", "Stairs"), classes=("IfcStair",),
             stamps=("stair", "steel_stair"), dims=("overall", "height")),
    Category("rampa", "RMP", ("Rampa", "Ramp"), ("Rampas", "Ramps"), classes=("IfcRamp",), stamps=("ramp",),
             dims=("overall", "height")),
    Category("pilar", "PL", ("Pilar", "Column"), ("Pilares", "Columns"), classes=("IfcColumn",),
             dims=("overall", "height"), handed=False),
    Category("viga", "VG", ("Viga", "Beam"), ("Vigas", "Beams"), classes=("IfcBeam",), dims=("overall", "height"),
             handed=False),
    Category("estrutura_metalica", "EST", ("Elemento estrutural metálico", "Steel member"),
             ("Estruturas metálicas", "Steel structures"), classes=("IfcMember", "IfcPlate"),
             stamps=("steel_member", "steel_part"),      # (0.717; a steel column or beam: taken by its section)
             dims=("overall", "height"), handed=False, views=("iso", "image", "shop", "plan", "location")),
    Category("revestimento", "RV", ("Revestimento", "Covering"), ("Revestimentos", "Coverings"),
             classes=("IfcCovering",), dims=("overall", "thickness"), handed=False),
    Category("painel", "PN", ("Painel", "Panel"), ("Painéis", "Panels"), words=r"painel|panel|perfurad",
             dims=("overall", "thickness"), handed=False),
    Category("vegetacao", "VEG", ("Vegetação", "Planting"), ("Vegetação", "Planting"),
             classes=("IfcGeographicElement",), words=r"[aá]rvore|arbust|planta\b|tree|shrub", handed=False),
    Category("mobiliario", "MOB", ("Mobiliário", "Furniture"), ("Mobiliário", "Furniture"),
             classes=("IfcFurniture", "IfcFurnishingElement", "IfcSystemFurnitureElement"),
             dims=("overall", "height"), handed=False),
)
OUT = Category("outro", "CMP", ("Componente", "Component"), ("Componentes", "Components"), handed=True)
BY_KEY = {c.key: c for c in CATEGORIES + (OUT,)}
# (the order a piece is tried in: the most particular first — a worktop is furniture too; a mirror is glass)
_ORDER = ("bancada", "armario", "espelho", "corrimao", "guarda", "porta", "janela", "sanitario", "luminaria",
          "equipamento", "escada", "rampa", "pilar", "viga", "estrutura_metalica", "revestimento", "painel",
          "vegetacao", "vidro", "mobiliario")


def get(key):
    return BY_KEY.get(key, OUT)


def name(key, lang="pt", plural=False):
    c = get(key)
    words = c.plural if plural else c.names
    return words[0 if lang == "pt" else 1]


def classify(ifc_class, stamp="", predefined="", words=""):
    """The category key of a piece: its IFC class, the program's stamp «Elemento», its PredefinedType, and the
    words of its name, its type's and its object type's (one text)."""
    text = str(words or "")
    pre = str(predefined or "").upper()
    for key in _ORDER:
        c = BY_KEY[key]
        if stamp and stamp in c.stamps:
            return key
        if (ifc_class, pre) in c.predefined:
            return key
    for key in _ORDER:
        c = BY_KEY[key]
        if c.words and re.search(c.words, text, re.IGNORECASE) and (not c.classes or ifc_class in c.classes
                                                                    or key in ("bancada", "armario", "espelho",
                                                                               "corrimao", "painel", "vidro")):
            if key in ("vidro", "espelho", "painel") and ifc_class in ("IfcWindow", "IfcDoor"):
                continue
            return key
    for key in _ORDER:
        if ifc_class in BY_KEY[key].classes:
            return key
    return OUT.key
