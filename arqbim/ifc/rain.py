"""(0.741) What the rainwater goes down by, in the IFC, mixed into IfcModel (core/mep/rain.py; docs/ARQSYNTH_AUTOMEP.md §7-P): a gutter's
outlet — the mouth in its bottom the downpipe goes into, with the strainer that keeps the leaves out — and a flat roof's drain with its way
out to the side. Both are IfcWasteTerminal; each has the connection its downpipe starts from. The gutters are in architecture.py, the plain
drains of the tool «Ralo» in roofs.py: one of those is given its connection here when the program takes a pipe to it.

ArqSynth_Parametros: Elemento "rain" (an outlet) | "drain" (a roof's drain, as the tool's), Pluvial (its kind), Diametro (m, its pipe's),
Calha (an outlet's gutter), Cobertura (a drain's roof)."""

import math

import numpy as np

import ifcopenshell.api as api
import ifcopenshell.api.system  # noqa: F401

from ..core.mep import pieces as pc
from .sanitary import fixture_frame

OUTLET, DRAIN = "outlet", "drain"
DOWN = np.array((0.0, 0.0, -1.0))
INTO = 0.005                        # m: the downpipe goes this much into the gutter's bottom
UNDER = 0.03                        # m: a drain's pipe is this much under the roof's top
SPIGOT = 0.10                       # m: …and leaves it this far from its middle
UP = (0.0, 0.0, 1.0)


def _strainer(r, high, low):
    """A strainer against leaves: a dome of ribs over a ring (its parts)."""
    out = [pc._turn([(r - 0.004, low), (r, low), (r, low + 0.008), (r - 0.004, low + 0.008)], (0.0, 0.0, 0.0), UP, "plastic")]
    arc = [(r * math.cos(a), low + 0.004 + (high - 0.004) * math.sin(a)) for a in (k * math.pi / 2 / 5 for k in range(6))]
    inner = [(max(x - 0.004, 0.0), z - 0.003) for x, z in arc]
    for k in range(4):                                  # (four ribs across, each a thin dome pushed along)
        a = k * math.pi / 4
        way, side = (-math.sin(a), math.cos(a), 0.0), (math.cos(a), math.sin(a), 0.0)
        # (an outline's second axis is way × side: down here, so its heights are given the other way up)
        ring = [(x, -z) for x, z in arc] + [(-x, -z) for x, z in reversed(arc[:-1])] + [(-x, -z) for x, z in inner[:-1]] + [(x, -z) for x, z in reversed(inner)]
        at = tuple(-0.002 * c for c in way)
        out.append(pc._push(ring, at, way, 0.004, "plastic", side))
    return out


def _outlet(d):
    """An outlet's parts, its axes: Z up, the middle of the gutter's bottom at 0."""
    r = d / 2.0
    w = max(0.0025, 0.030 * d)
    return [pc._turn([(r, -0.060), (r + w, -0.060), (r + w, 0.0), (r, 0.0)], (0.0, 0.0, 0.0), UP, "plastic"),          # (its sleeve, under it)
            pc._turn([(r + w, -0.006), (r + 0.014, -0.006), (r + 0.014, 0.0), (r + w, 0.0)], (0.0, 0.0, 0.0), UP, "plastic"),
            pc._turn([(r - 0.002, 0.006), (r + 0.012, 0.006), (r + 0.012, 0.009), (r - 0.002, 0.009)], (0.0, 0.0, 0.0), UP, "plastic"),
            *_strainer(r - 0.003, 0.032, 0.009)]


def _drain(d):
    """A drain's parts, its axes: Z up from the roof's top, X the way its pipe goes out."""
    r, axis = d / 2.0, -(UNDER + d / 2.0)
    bowl, low = max(0.070, r + 0.012), axis - r - 0.012
    w = max(0.0025, 0.030 * d)
    return [pc._turn([(bowl, low), (bowl + 0.005, low), (bowl + 0.005, 0.0), (bowl, 0.0)], (0.0, 0.0, 0.0), UP, "plastic"),
            pc._turn([(0.0, low - 0.004), (bowl + 0.005, low - 0.004), (bowl + 0.005, low), (0.0, low)], (0.0, 0.0, 0.0), UP, "plastic"),
            pc._turn([(bowl + 0.005, 0.0), (bowl + 0.055, 0.0), (bowl + 0.055, 0.004), (bowl + 0.005, 0.004)], (0.0, 0.0, 0.0), UP, "plastic"),
            pc._turn([(r, bowl - 0.004), (r + w, bowl - 0.004), (r + w, SPIGOT + 0.03), (r, SPIGOT + 0.03)], (0.0, 0.0, axis), (1.0, 0.0, 0.0), "plastic"),
            *_strainer(bowl, 0.060, 0.004)]


def outlet_port(at, d):
    """Where an outlet's downpipe starts."""
    return (float(at[0]), float(at[1]), float(at[2]) + INTO)


def drain_port(at, way, d):
    """Where the pipe of a drain on a roof's top starts, to go out `way` (x, y)."""
    return (float(at[0]) + way[0] * SPIGOT, float(at[1]) + way[1] * SPIGOT, float(at[2]) - UNDER - d / 2.0)


class RainMixin:
    def _rain_body(self, element, solids, lang):
        f, u = self.file, 1.0 / self.unit_scale
        items = []
        for s in solids:
            side, way = np.asarray(s.side, float), np.asarray(s.way, float)
            if s.form == "turn":
                items.append(self._turned_solid(s.outline, s.at, way, side))
                continue
            curve = f.createIfcPolyline([f.createIfcCartesianPoint((float(a * u), float(b * u))) for a, b in [*s.outline, s.outline[0]]])
            place = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(tuple(float(c * u) for c in s.at)), f.createIfcDirection(tuple(map(float, way))),
                                                f.createIfcDirection(tuple(map(float, side))))
            items.append(f.createIfcExtrudedAreaSolid(f.createIfcArbitraryClosedProfileDef("AREA", None, curve), place,
                                                      f.createIfcDirection((0.0, 0.0, 1.0)), float(s.long * u)))
        api.geometry.assign_representation(f, product=element, representation=f.createIfcShapeRepresentation(
            self.body, self.body.ContextIdentifier, "SweptSolid", items))
        material = self._material("pvc", lang)
        for item in items:
            f.createIfcStyledItem(item, [self._material_style(material)], None)
        self._loose_material(element, [material], lang)

    def _rain_port(self, element, at, way, lang):
        port = api.system.add_port(self.file, element=element)
        port.Name, port.PredefinedType, port.SystemType, port.FlowDirection = "outlet", "PIPE", "RAINWATER", "SOURCE"
        self._place(port, self._port_frame(np.asarray(at, float), np.asarray(way, float)))
        self.set_system([element.GlobalId], "rain", lang)
        return port

    def _add_rain(self, kind, at, turn, d, name, storey, lang, solids):
        f = self.file
        e = api.root.create_entity(f, ifc_class="IfcWasteTerminal", name=name, predefined_type="ROOFDRAIN" if kind == DRAIN else "USERDEFINED")
        if kind != DRAIN:
            e.ObjectType = "GUTTEROUTLET"
        self._place(e, fixture_frame(np.asarray(at, float), turn))
        self._rain_body(e, solids, lang)
        container = self.storey(storey) if storey is not None else self.storey_at(float(at[2]))
        api.spatial.assign_container(f, products=[e], relating_structure=container)
        self._mark(e, "drain" if kind == DRAIN else "rain")
        self._set_params(e, {"Pluvial": kind, "Diametro": float(d)})
        return e

    def add_gutter_outlet(self, at, turn, d, gutter, name, storey=None, lang="pt"):
        """A gutter's outlet for a downpipe of diameter d (m): `at` the middle of the gutter's bottom, outside. Returns it."""
        e = self._add_rain(OUTLET, at, turn, d, name, storey, lang, _outlet(d))
        self._set_params(e, {"Calha": gutter})
        self._rain_port(e, outlet_port(at, d), DOWN, lang)
        return e

    def add_side_drain(self, at, turn, d, roof, name, storey=None, lang="pt"):
        """A drain on a flat roof's top (at) whose pipe, of diameter d (m), goes out to the side: along `turn` degrees. Returns it."""
        e = self._add_rain(DRAIN, at, turn, d, name, storey, lang, _drain(d))
        self._set_params(e, {"Cobertura": roof})
        way = (math.cos(math.radians(turn)), math.sin(math.radians(turn)))
        self._rain_port(e, drain_port(at, way, d), (*way, 0.0), lang)
        return e

    def give_drain_port(self, guid, way, d, lang="pt"):
        """A drain of the tool's given the connection its pipe starts from (its own, if it has one)."""
        found = [p for p in self.ports(guid) if self.port_system(p) == "rain"]
        if found:
            return found[0]
        e = self.by_guid(guid)
        self._set_params(e, {"Diametro": float(d)})
        return self._rain_port(e, drain_port(self._placement_si(e)[:3, 3], way, d), (*way, 0.0), lang)

    def rain_params(self, guid):
        """{kind, at (3,), turn, d (m or None), host (its gutter or roof)} of an outlet or a roof's drain, whoever made it, or None."""
        e = self.by_guid(guid)
        if e is None or not e.is_a("IfcWasteTerminal"):
            return None
        p = self._params(e)
        kind = p.get("Pluvial") if p.get("Pluvial") in (OUTLET, DRAIN) else DRAIN if getattr(e, "PredefinedType", None) == "ROOFDRAIN" else None
        if kind is None:
            return None
        m = self._placement_si(e)
        try:
            d = float(p.get("Diametro") or 0.0) or None
        except (TypeError, ValueError):
            d = None
        return {"kind": kind, "at": m[:3, 3].copy(), "turn": math.degrees(math.atan2(m[1, 0], m[0, 0])), "d": d,
                "host": p.get("Calha") or p.get("Cobertura") or None}
