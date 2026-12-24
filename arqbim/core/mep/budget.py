"""(0.744) What the networks take and what it costs (docs/ARQSYNTH_AUTOMEP.md §7-S; the request's §44): the articles of the measurements,
the quantities that are not in the model and are worked out from it, the sums.

An article is a product or a piece of work with a code of its own (`TUBO.MULTI.20`), the same in every project: its price is the
architect's, given once, and good wherever the article is. There is no price in the program, and an article with none is said to have none:
it is never taken for free.

What is measured (the pipes, the valves, the tanks…) is told apart from what is estimated (the supports, the trenches, the wires…), each
estimate with the sum it comes from. The estimates' numbers are the program's own, TO CONFIRM (docs/VALORES-A-CONFIRMAR.md §36)."""

import math
import re
import unicodedata
from dataclasses import dataclass, field

CHAPTERS = ("cold", "hot", "drains", "rain", "reuse", "gas", "hvac", "power", "telecom", "solar", "fire", "fixtures", "other", "works", "tests",
            "yearly")
YEARLY = "yearly"                   # what is paid every year: beside the works, never in their sum
RATES = {"waste": 50.0, "contingency": 100.0, "vat": 100.0}         # %, the most of each; none until the architect says so
PRICE_MOST = 1e7
JOINTS = "LIGACOES."                # the bends, tees and reducers of a kind of pipe: with no price of their own, in the pipe's

# ---- the estimates (TO CONFIRM)
SUPPORTS = ((25.0, 1.0), (50.0, 1.5), (math.inf, 2.0))      # water and gas: (up to this diameter in mm, m between supports)
DRAIN_SUPPORT = 10.0                # a drain that is not upright: as many diameters between supports…
DRAIN_LEAST = 0.50                  # …and no less than this (m)
UPRIGHT_SUPPORT = 2.0               # a stack, a downpipe
DUCT_SUPPORT = 2.0
TRENCH_SIDE = 0.20                  # m on each side of a buried pipe
BED = 0.10                          # m of sand under it, and over it
PIT_SIDE = 0.30                     # m round a buried chamber or tank
WIRES = 3                           # a circuit's: phase, neutral and earth


def slug(text):
    """A text as a code: «Tubo multicamada Ø20» → «TUBO-MULTICAMADA-D20»."""
    plain = unicodedata.normalize("NFKD", str(text or "").replace("Ø", "D")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]+", "-", plain).strip("-") or "SEM-NOME"


# the program's own pipes, conduits and ducts by their catalogue key: (what the key is like, the family of the article)
FAMILIES = ((r"(?:tubo|esgoto)_(\d+)", "PVC"), (r"agua_(\d+)", "MULTI"), (r"gas_cobre_(\d+)", "COBRE"), (r"cobre_(\d+)", "FRIO"),
            (r"tubo_vd(\d+)", "VD"), (r"conduta_(\w+)", "CONDUTA"))


def family(key, name=""):
    """(the family of a pipe's type, its size as a code) — of another program's, or of the architect's: its name."""
    for like, what in FAMILIES:
        found = re.fullmatch(like, key or "")
        if found:
            return what, found.group(1).upper()
    return slug(name), ""


def support_step(system, mm, upright):
    """m between the supports of a pipe."""
    if system == "duct":
        return DUCT_SUPPORT
    if system == "drain":
        return UPRIGHT_SUPPORT if upright else max(DRAIN_LEAST, DRAIN_SUPPORT * mm / 1000.0)
    return next(step for most, step in SUPPORTS if mm <= most)


def trench(length, mm, deep):
    """(m³ dug, m³ of sand) of a buried pipe: deep, how far its underside is from the ground on average."""
    d = mm / 1000.0
    wide = d + 2 * TRENCH_SIDE
    dug = length * wide * max(deep + BED, 0.0)
    sand = length * (wide * min(d + 2 * BED, max(deep + BED, 0.0)) - math.pi * d * d / 4)
    return dug, max(sand, 0.0)


def pit(across, along, deep):
    """m³ dug for a chamber or a tank that goes `deep` into the ground."""
    return (across + 2 * PIT_SIDE) * (along + 2 * PIT_SIDE) * (deep + BED) if deep > 0 else 0.0


# ---------------------------------------------------------------- the measurements

@dataclass
class Line:
    """An article in a chapter."""
    chapter: str
    code: str
    words: str
    unit: str                                       # "m" | "un" | "m3" | "vg"
    amount: float = 0.0
    estimated: bool = False
    how: str = ""                                   # an estimate's sum, in words
    guids: list = field(default_factory=list)       # what it is measured on

    @property
    def key(self):
        return self.chapter, self.code

    @property
    def quantity(self):
        """As it is written, and as it is multiplied: whole pieces, metres to the centimetre."""
        return float(math.ceil(self.amount - 1e-6)) if self.unit in ("un", "vg") else round(self.amount, 2)


class Lines:
    """The lines as they are gathered: an article once in each chapter."""

    def __init__(self):
        self._lines = {}

    def add(self, chapter, code, words, unit, amount=1.0, guid=None, estimated=False):
        line = self._lines.get((chapter, code))
        if line is None:
            line = self._lines[(chapter, code)] = Line(chapter, code, words, unit, 0.0, estimated)
        line.amount += float(amount)
        if guid is not None and (not line.guids or line.guids[-1] != guid):
            line.guids.append(guid)
        return line

    def get(self, chapter, code):
        return self._lines.get((chapter, code))

    def sorted(self):
        """By chapter; in each what is measured first, by code (its numbers as numbers), then what is estimated."""
        def natural(text):
            return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", text) if x]
        return sorted((x for x in self._lines.values() if x.quantity > 0),
                      key=lambda x: (CHAPTERS.index(x.chapter), x.estimated, x.code.startswith(JOINTS), natural(x.code)))


# ---------------------------------------------------------------- the prices

class Doubtful(ValueError):
    """«1.250» where the decimals are told by a comma: a thousand and something, or one and a quarter?"""


def number(text, decimal=","):
    """A price as it was written («12,50», «1 250,00 €», «1.250,00»): its number, to three decimals; None: nothing written; ValueError: not
    one (Doubtful: it may be two). decimal: the mark of the decimals where it was written."""
    if text is None or isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        value = float(text)
    else:
        plain = re.sub(r"(?:€|\$|cve|eur|ecv)", "", str(text), flags=re.I)
        plain = re.sub(r"[\s\u00a0\u202f']", "", plain)
        if not plain:
            return None
        marks = [c for c in plain if c in ".,"]
        if len(set(marks)) == 2:                        # (the last of them is the decimals')
            last = max(plain.rfind(","), plain.rfind("."))
            plain = re.sub(r"[.,]", "", plain[:last]) + "." + plain[last + 1:]
        elif len(marks) > 1:                            # («1.250.000»: only the thousands' are there twice)
            if not re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", plain):
                raise ValueError(text)
            plain = re.sub(r"[.,]", "", plain)
        elif marks and marks[0] != decimal and re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", plain):
            raise Doubtful(text)
        plain = plain.replace(",", ".")
        if not re.fullmatch(r"\d+(?:\.\d*)?|\.\d+", plain):
            raise ValueError(text)
        value = float(plain)
    if not math.isfinite(value) or not 0 <= value <= PRICE_MOST:
        raise ValueError(text)
    return round(value, 3)


def clean(data):
    """What is kept with a project, as it should be: {"prices": {code: [material or None, labour or None]}, "rates": {of RATES: %}}."""
    data = data if isinstance(data, dict) else {}
    prices, rates = {}, {}
    for code, pair in (data.get("prices") or {}).items() if isinstance(data.get("prices"), dict) else ():
        try:
            both = [number(x) for x in list(pair)[:2]]
        except (TypeError, ValueError):
            continue
        if len(both) == 2 and any(x is not None for x in both):
            prices[str(code)] = both
    for key, most in RATES.items():
        value = (data.get("rates") or {}).get(key) if isinstance(data.get("rates"), dict) else None
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value <= most:
            rates[key] = round(float(value), 2)
    return {"prices": prices, "rates": rates}


def cents(value):
    """Money, to the cent: half a cent up, as a spreadsheet does (1 × 99,125 is 99,13)."""
    return math.floor(value * 100.0 + 0.5 + 1e-6) / 100.0


@dataclass
class Priced:
    """A Line with the architect's price."""
    line: Line
    material: float = None                          # a unit's, None: not given
    labour: float = None
    included: bool = False                          # in the price of the pipe it is of

    @property
    def cost(self):
        if self.material is None and self.labour is None:
            return None
        return cents(self.line.quantity * ((self.material or 0.0) + (self.labour or 0.0)))

    @property
    def missing(self):
        return self.cost is None and not self.included


def priced(lines, prices):
    return [Priced(x, *(prices.get(x.code) or (None, None)), included=x.code.startswith(JOINTS) and x.code not in prices) for x in lines]


@dataclass
class Sums:
    """The budget: what the articles with a price come to, and what is added to it."""
    chapters: dict = field(default_factory=dict)    # {chapter: [material, labour, its cost, how many articles with no price, how many with one]}
    measured: float = 0.0
    estimated: float = 0.0
    missing: list = field(default_factory=list)     # [Line] with no price, the works'
    priced: int = 0
    waste: float = 0.0
    contingency: float = 0.0
    vat: float = 0.0
    yearly: float = 0.0
    yearly_missing: list = field(default_factory=list)
    rates: dict = field(default_factory=dict)

    @property
    def net(self):
        return cents(self.measured + self.estimated)

    @property
    def before_vat(self):
        return cents(self.net + self.waste + self.contingency)

    @property
    def total(self):
        return cents(self.before_vat + self.vat)


def sums(rows, rates):
    """The Sums of Priced lines. The waste is on the material of what is measured by the metre in the model; the contingency on the works
    with their waste; the tax on all of it. The yearly work is apart."""
    out, by_metre = Sums(rates=dict(rates)), 0.0
    for x in rows:
        one = out.chapters.setdefault(x.line.chapter, [0.0, 0.0, 0.0, 0, 0])
        cost, yearly = x.cost, x.line.chapter == YEARLY
        if cost is None:
            if x.missing:
                one[3] += 1
                (out.yearly_missing if yearly else out.missing).append(x.line)
            continue
        material = cents(x.line.quantity * (x.material or 0.0))
        one[0] = cents(one[0] + material)
        one[1] = cents(one[1] + cost - material)
        one[2] = cents(one[2] + cost)
        one[4] += 1
        if yearly:
            out.yearly = cents(out.yearly + cost)
            continue
        out.priced += 1
        if x.line.estimated:
            out.estimated = cents(out.estimated + cost)
        else:
            out.measured = cents(out.measured + cost)
            by_metre += material if x.line.unit == "m" else 0.0
    out.waste = cents(by_metre * rates.get("waste", 0.0) / 100.0)
    out.contingency = cents((out.net + out.waste) * rates.get("contingency", 0.0) / 100.0)
    out.vat = cents(out.before_vat * rates.get("vat", 0.0) / 100.0)
    return out


# ---------------------------------------------------------------- two ways of laying the same networks

def compare(many):
    """What several measurements ([[Priced]], each of one way of laying the same networks) cost, over the same articles: ([cost of each],
    [Line] left out for having no price) — or (None, [those pipes]) when a pipe of any of them has no price: there is nothing to compare."""
    missing = {}
    for rows in many:
        for x in rows:
            if x.missing:
                missing.setdefault(x.line.code, x.line)
    pipes = [line for line in missing.values() if line.unit == "m" and not line.estimated]
    if pipes or not any(x.cost is not None for rows in many for x in rows):
        return None, pipes or list(missing.values())
    return [cents(sum(x.cost for x in rows if x.cost is not None)) for rows in many], list(missing.values())


# ---------------------------------------------------------------- a list of prices from a file

HEADS = {"code": ("artigo", "codigo", "article", "code"), "material": ("material", "price_material"),
         "labour": ("mao de obra", "labour", "labor", "price_labour")}


def _head(text):
    plain = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[\s-]+", " ", plain.split("(")[0]).strip()


def read_prices(table):
    """({code: [material, labour]}, [codes given twice with two prices], [(code, what was written)] that are no price) of a table — a list
    of rows, its headings in one of the first — with a column of articles and one, or both, of prices; None: it has no such columns."""
    for at, row in enumerate(table[:12]):
        heads = [_head(x) for x in row]
        where = {what: next((k for k, h in enumerate(heads) if h in names), None) for what, names in HEADS.items()}
        if where["code"] is not None and (where["material"] is not None or where["labour"] is not None):
            break
    else:
        return None
    decimal = "," if heads[where["code"]] in HEADS["code"][:2] else "."         # (written by a program in Portuguese, or in English)
    out, twice, wrong = {}, [], []
    for row in table[at + 1:]:
        code = str(row[where["code"]] if where["code"] < len(row) and row[where["code"]] is not None else "").strip().upper()
        if not code:
            continue
        pair = []
        for what in ("material", "labour"):
            k = where[what]
            raw = row[k] if k is not None and k < len(row) else None
            try:
                pair.append(number(raw, decimal))
            except ValueError:
                pair.append(None)
                wrong.append((code, str(raw)))
        if pair == [None, None]:
            continue
        if code in out and out[code] != pair:
            twice.append(code)
            continue
        out[code] = pair
    return out, twice, wrong
