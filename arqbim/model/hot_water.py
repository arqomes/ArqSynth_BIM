"""(0.638) The hot water worked out (chapter F, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md):

- each water heater (core/appliances.HEATERS: an electric storage heater, a gas one, a heat pump): the dwelling it is
  in and its occupants (its bedrooms: core/hot_water.py), a day's consumption and a year's energy, the hot network
  that leaves it (model/water_calc.py: "source") with its fixtures and design flow — and whether its capacity is
  what that asks (a tank: a day's consumption; a gas one: the design flow);
- each fixture on a hot network: the heater its water comes from, the pipes' length and water between them, the wait
  for hot water at its tap — and whether a return pipe is the practice (over 3 litres standing).

Read from the model each time it is asked (kept until the document changes: model/kept.py)."""

from ..core import hot_water as hw
from ..core.appliances import HEATERS
from . import water_calc
from .kept import Kept

_KEPT = Kept()


def _dwellings(doc):
    """(room_at(storey, x, y) -> the dwelling there or None, the dwellings) — from the Verifier's facts."""
    from shapely.geometry import Point, Polygon
    from ..verify import reader
    try:
        facts = reader.read(doc)
    except Exception:                                       # noqa: BLE001 (the model being read)
        return (lambda storey, x, y: None), []
    polys = []
    for guid, info in facts.infos.items():
        poly = Polygon(info["outline"], info["holes"])
        polys.append((info["storey"], poly if poly.is_valid else poly.buffer(0), guid))

    def at(storey, x, y):
        here = Point(x, y)
        holding = [(poly.area, guid) for s, poly, guid in polys if s == storey and poly.contains(here)]
        return facts.dwelling_of(min(holding)[1]) if holding else None

    return at, list(facts.dwellings)


def heaters(doc):
    """[{"guid", "name", "kind", "how" ("storage" | "instant"), "capacity", "dwelling" (its name, "" when none),
    "people" (None: not known), "daily" (l), "energy" (kWh a year), "fixtures" (how many its hot water reaches),
    "flow" (its hot network's design flow l/s; None: no hot pipe leaves it), "cold" (the cold water reaches it),
    "needed" (None: not known), "status": "" | "small" | "no_hot" | "no_cold" | "no_rooms"}] — every water heater."""
    kept = _KEPT.get(doc, "heaters")
    if kept is not Kept.MISS:
        return kept
    ifc = doc.ifc
    out = []
    try:
        found = [(o, ifc.appliance_params(o.id)) for o in doc.objects.values() if getattr(o, "is_bim", False)
                 and o.ifc_class in ("IfcElectricAppliance", "IfcBurner") and ifc.kind_of(o.id) == "appliance"]
        found = [(o, p) for o, p in found if p["kind"] in HEATERS]
        if not found:
            return _KEPT.put(doc, out, "heaters")
        nets = water_calc.networks(doc)
    except RuntimeError:                                    # (the IFC still being read)
        return []
    at, dwellings = _dwellings(doc)
    from . import mep
    said = mep.settings(doc)["occupants"]                   # (0.724) how many people the architect said there are
    for o, p in found:
        how = HEATERS[p["kind"]][0]
        home = at(o.storey, float(p["back"][0]), float(p["back"][1]))
        if home is None and len(dwellings) == 1:            # (in the garage, on a balcony: the only dwelling's)
            home = dwellings[0]
        people = hw.occupants(home.bedrooms) if home is not None else None
        if said and len(found) == 1:
            people = said                                   # (one heater for them all: not the convention's)
        hot = next((n for n in nets if n["system"] == "hot" and n.get("source") == o.id), None)
        flow = hot["pipes"][hot["entry"][0]]["qc"] if hot is not None and not hot["why"] else None
        cold = any(n["system"] == "cold" and o.id in n["fixtures"] for n in nets)
        needed = hw.needed(how, people, flow)
        if hot is None:
            status = "no_hot"
        elif not cold:
            status = "no_cold"
        elif needed is None:
            status = "no_rooms"
        else:
            status = "small" if p["capacity"] < needed - 1e-6 else ""
        out.append({"guid": o.id, "name": o.name or "", "kind": p["kind"], "how": how, "capacity": p["capacity"],
                    "dwelling": home.name if home is not None else "", "people": people,
                    "daily": hw.daily(people) if people else None, "energy": hw.energy(people) if people else None,
                    "fixtures": len(hot["fixtures"]) if hot is not None else 0, "flow": flow, "cold": cold,
                    "needed": needed, "status": status})
    return _KEPT.put(doc, out, "heaters")


def of_heater(doc, guid):
    return next((h for h in heaters(doc) if h["guid"] == guid), None)


def waits(doc):
    """[{"guid", "name", "heater" (GlobalId or None: the network leaves no heater), "heater_name", "run" (m),
    "volume" (l), "wait" (s), "status": "" | "long" | "no_heater"}] — every fixture on a hot network, the longest
    wait first."""
    out = []
    for net in water_calc.networks(doc):
        if net["system"] != "hot" or net["why"]:
            continue
        source = net.get("source")
        heater = doc.get(source) if source else None
        for guid, f in net["fixtures"].items():
            obj = doc.get(guid)
            volume = f.get("volume", 0.0)
            out.append({"guid": guid, "name": getattr(obj, "name", "") or "", "heater": source,
                        "heater_name": getattr(heater, "name", "") or "", "run": f.get("run", 0.0),
                        "volume": volume if source else None,
                        "wait": hw.wait(volume, f["flow"]) if source else None,
                        "status": "no_heater" if not source else "long" if volume > hw.RETURN_VOLUME + 1e-9 else ""})
    return sorted(out, key=lambda r: (-(r["volume"] or 0.0), r["name"]))


def capacity_text(how, value):
    """«100 l», «14 l/min» — or «—»."""
    if value is None:
        return "—"
    return "{:.0f} {}".format(value, "l" if how == "storage" else "l/min")


def rows(doc):
    """«Água quente: equipamento» — a line a heater: dicts with "guid", "kind" "hot_water", "name", "heater_kind",
    "dwelling_name", "people", "daily_l" (l a day), "energy_kwh" (kWh a year), "fixtures_n", "heater_capacity",
    "heater_needed" (texts with their unit), "status"."""
    from ..i18n import t
    out = []
    for h in heaters(doc):
        out.append({"guid": h["guid"], "kind": "hot_water", "name": h["name"], "type": t("appliance." + h["kind"]),
                    "storey": "", "heater_kind": t("appliance." + h["kind"]), "dwelling_name": h["dwelling"] or "—",
                    "people": h["people"], "daily_l": h["daily"], "energy_kwh": h["energy"],
                    "fixtures_n": h["fixtures"], "heater_capacity": capacity_text(h["how"], h["capacity"]),
                    "heater_needed": capacity_text(h["how"], h["needed"]),
                    "status": t("hot." + h["status"]) if h["status"] else t("water.ok")})
    return out


def wait_rows(doc):
    """«Água quente: espera nos aparelhos» — a line a fixture with hot water, the longest wait first: dicts with
    "guid", "kind" "hot_wait", "name", "heater_name", "run_m" (m), "volume_l" (l), "wait_s" (s), "status"."""
    from ..i18n import t
    out = []
    for r in waits(doc):
        out.append({"guid": r["guid"], "kind": "hot_wait", "name": r["name"], "type": "", "storey": "",
                    "heater_name": r["heater_name"] or "—", "run_m": r["run"], "volume_l": r["volume"],
                    "wait_s": r["wait"], "status": t("hot." + r["status"]) if r["status"] else t("water.ok")})
    return out
