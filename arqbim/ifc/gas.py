"""(0.736) A gas installation's own pieces in the IFC, mixed into IfcModel (core/mep/gas.py): the bottles' cabinet against an outer wall
(IfcTank, PRESSUREVESSEL), the box with the general cut-off of a tank's or the street's gas (IfcValve, SAFETYCUTOFF), a dwelling's meter
(IfcFlowMeter, GASMETER) and an appliance's tap (IfcValve, GASCOCK), on its pipe. The first three have the connections their pipes start
from and end at; the tap stands on the pipe and does not cut it.

ArqSynth_Parametros: Elemento "gas", Gas (its kind)."""

import math

import numpy as np

import ifcopenshell.api as api
import ifcopenshell.api.system  # noqa: F401

from ..core.mep import gas as gs
from .sanitary import fixture_frame

CLASSES = {gs.BOTTLES: ("IfcTank", "PRESSUREVESSEL"), gs.BOX: ("IfcValve", "SAFETYCUTOFF"), gs.METER: ("IfcFlowMeter", "GASMETER"),
           gs.COCK: ("IfcValve", "GASCOCK")}
READ = {"GASMETER": gs.METER, "GASCOCK": gs.COCK}       # another program's, told by what it says it is
UP = (0.0, 0.0, 1.0)


def _pieces(kind):
    """[(the middle of its base, up, (across, deep), high, material)] in its own axes: x along the wall, y out of it."""
    w, d, h = gs.SIZES[kind]
    z = gs.BASE.get(kind, 0.0)
    if kind == gs.BOTTLES:                              # (a ventilated metal cabinet with two doors, on a plinth)
        out = [((0.0, d / 2, z), UP, (w, d), 0.06, "tinta_cinza"), ((0.0, d / 2 - 0.02, z + 0.06), UP, (w - 0.02, d - 0.04), h - 0.09, "tinta_cinza"),
               ((0.0, d / 2, z + h - 0.03), UP, (w, d), 0.03, "tinta_cinza")]
        for side in (-1.0, 1.0):
            x = side * w / 4
            out.append(((x, d - 0.03, z + 0.08), UP, (w / 2 - 0.03, 0.02), h - 0.13, "aluminio"))
            out += [((x, d - 0.017, z + at), UP, (w / 2 - 0.12, 0.006), 0.012, "aco_preto") for at in (0.14, 0.18, 0.22, h - 0.21, h - 0.17, h - 0.13)]
            out.append(((side * 0.05, d - 0.012, z + 0.62), UP, (0.014, 0.016), 0.14, "aco_preto"))
        return out
    if kind == gs.BOX:                                  # (its box, its door, the plate that says what it is)
        return [((0.0, d / 2 - 0.01, z), UP, (w, d - 0.02), h, "tinta_cinza"), ((0.0, d - 0.014, z + 0.01), UP, (w - 0.02, 0.012), h - 0.02, "aluminio"),
                ((0.0, d - 0.006, z + h - 0.14), UP, (0.14, 0.004), 0.07, "tinta_ocre"), ((w / 2 - 0.04, d - 0.004, z + h / 2 - 0.05), UP, (0.012, 0.008), 0.09, "aco_preto")]
    if kind == gs.METER:                                # (its case, its figures, the two unions on top)
        return [((0.0, d / 2, z), UP, (w, d - 0.03), h - 0.12, "tinta_cinza"), ((0.0, d - 0.012, z + 0.15), UP, (0.17, 0.006), 0.08, "aco_preto")] + [
            ((side * gs.INLET, gs.IN, z + h - 0.12), UP, (0.034, 0.034), 0.12, "aco") for side in (-1.0, 1.0)]
    return [((0.0, 0.0, -h / 2), UP, (w * 0.8, d * 0.8), h, "aco"),            # (a tap: round its pipe, its lever)
            ((0.0, d * 0.4, -0.007), UP, (0.014, 0.024), 0.014, "aco"), ((0.0, d * 0.4 + 0.016, -0.045), UP, (0.018, 0.008), 0.09, "tinta_ocre")]


def ports_of(kind):
    """[(name, "SOURCE" | "SINK", (x, y, z) in its axes)]: where its pipes are joined, all from above."""
    if kind == gs.COCK:
        return []
    top = gs.BASE[kind] + gs.SIZES[kind][2]
    if kind == gs.METER:
        return [("inlet", "SINK", (-gs.INLET, gs.IN, top)), ("outlet", "SOURCE", (gs.INLET, gs.IN, top))]
    return [("outlet", "SOURCE", (0.0, gs.IN, top))]


def port_at(kind, name, at, turn):
    """(x, y, z) of a connection of one of these standing there."""
    m = fixture_frame(np.asarray(at, float), turn)
    spot = next(p for n, _f, p in ports_of(kind) if n == name)
    return tuple(float(v) for v in m[:3, 3] + m[:3, :3] @ np.asarray(spot, float))


class GasMixin:
    def add_gas(self, kind, at, turn, name, storey=None, lang="pt"):
        """One of these with the middle of its back at `at` (3,: at its floor, the ground), along `turn` degrees — a tap: on its pipe's axis
        at its own height. Returns it."""
        f = self.file
        cls, predefined = CLASSES[kind]
        element = api.root.create_entity(f, ifc_class=cls, name=name, predefined_type=predefined)
        m = fixture_frame(np.asarray(at, float), turn)
        self._place(element, m)
        self._solar_body(element, _pieces(kind), lang)              # (pieces, each with its colour: ifc/solar.py)
        container = self.storey(storey) if storey is not None else self.storey_at(float(at[2]))
        api.spatial.assign_container(f, products=[element], relating_structure=container)
        self._mark(element, "gas")
        self._set_params(element, {"Gas": kind})
        for port_name, flow, spot in ports_of(kind):
            port = api.system.add_port(f, element=element)
            port.Name, port.PredefinedType, port.SystemType, port.FlowDirection = port_name, "PIPE", "GAS", flow
            self._place(port, self._port_frame(m[:3, 3] + m[:3, :3] @ np.asarray(spot, float), np.array(UP), m[:3, 0]))
        self.set_system([element.GlobalId], "gas", lang)
        return element

    def gas_params(self, guid):
        """{kind, at (3,), turn, made (by this program)} of one of these, or None."""
        e = self.by_guid(guid)
        if e is None or not (e.is_a("IfcTank") or e.is_a("IfcValve") or e.is_a("IfcFlowMeter")):
            return None
        own = self._params(e).get("Gas")
        kind = own if own in CLASSES else READ.get(getattr(e, "PredefinedType", None) or "")
        if kind is None:
            return None
        m = self._placement_si(e)
        return {"kind": kind, "at": m[:3, 3].copy(), "turn": math.degrees(math.atan2(m[1, 0], m[0, 0])), "made": own in CLASSES}
