"""Electrical points (0.143, Phase 6, step 4): outlets, switches, a data outlet, the distribution board and junction
boxes (IfcOutlet, IfcSwitchingDevice, IfcElectricDistributionBoard, IfcJunctionBox) made by the program, their back
against a wall at their usual height, each with its port (IfcDistributionPort CABLE) at its back where its cable
comes, and its symbol on a plan (sized on paper, as drawn by hand: the boxes themselves are a few centimetres).

Their frame, as the fixtures': the middle of the back at the floor; X along the wall, Y out into the room, Z up."""

import math

import numpy as np

import ifcopenshell.api as api
import ifcopenshell.api.system  # noqa: F401

from .sanitary import angle_of, fixture_frame

# kind -> (IFC class, PredefinedType, (width, depth, height) m, its middle's height over the floor, SystemType)
POINTS = {
    "outlet": ("IfcOutlet", "POWEROUTLET", (0.08, 0.045, 0.08), 0.30, "ELECTRICAL"),
    "outlet_double": ("IfcOutlet", "POWEROUTLET", (0.15, 0.045, 0.08), 0.30, "ELECTRICAL"),
    "outlet_counter": ("IfcOutlet", "POWEROUTLET", (0.08, 0.045, 0.08), 1.10, "ELECTRICAL"),
    "data_outlet": ("IfcOutlet", "DATAOUTLET", (0.08, 0.045, 0.08), 0.30, "DATA"),
    "switch": ("IfcSwitchingDevice", "TOGGLESWITCH", (0.08, 0.04, 0.08), 1.10, "LIGHTING"),
    "switch_two_way": ("IfcSwitchingDevice", "TOGGLESWITCH", (0.08, 0.04, 0.08), 1.10, "LIGHTING"),
    "board": ("IfcElectricDistributionBoard", "DISTRIBUTIONBOARD", (0.40, 0.12, 0.50), 1.50, "ELECTRICAL"),
    "junction_box": ("IfcJunctionBox", "POWER", (0.10, 0.05, 0.10), 2.30, "ELECTRICAL"),
}
# (0.641) fire safety equipment, put and drawn as the electrical points are — an extinguisher (its handle 1,20 m up),
# a hose reel, a manual call point, a siren, a smoke detector, an emergency light, an exit sign. Their last item: the
# system of their cable's port, None for what has no cable.
FIRE = ("extinguisher", "hose_reel", "alarm_button", "siren", "smoke_detector", "emergency_light", "exit_sign")
POINTS.update({
    "extinguisher": ("IfcFireSuppressionTerminal", "USERDEFINED", (0.16, 0.16, 0.50), 0.95, None),
    "hose_reel": ("IfcFireSuppressionTerminal", "HOSEREEL", (0.65, 0.20, 0.65), 1.30, None),
    "alarm_button": ("IfcAlarm", "MANUALPULLBOX", (0.10, 0.04, 0.10), 1.40, "SIGNAL"),
    "siren": ("IfcAlarm", "SIREN", (0.12, 0.08, 0.12), 2.20, "SIGNAL"),
    "smoke_detector": ("IfcSensor", "SMOKESENSOR", (0.10, 0.10, 0.05), 2.50, "SIGNAL"),
    "emergency_light": ("IfcLightFixture", "SECURITYLIGHTING", (0.30, 0.08, 0.12), 2.30, "LIGHTING"),
    "exit_sign": ("IfcDiscreteAccessory", "USERDEFINED", (0.30, 0.03, 0.15), 2.20, None),
})
OBJECT_TYPES = {"extinguisher": "FIREEXTINGUISHER", "exit_sign": "SAFETYSIGN"}      # (IFC's ObjectType, USERDEFINED)
FIRE_CLASSES = tuple(sorted({POINTS[k][0] for k in FIRE}))
# (0.733) telecommunications: a television's outlet, a Wi-Fi access point (in the ceiling), a dwelling's or a building's
# cabinet, an intercom's unit inside and its station at the door. With the data outlet they are DATA: on no circuit
TELECOM = ("tv_outlet", "wifi_point", "telecom_cabinet", "intercom", "door_station")
DATA = ("data_outlet",) + TELECOM
POINTS.update({
    "tv_outlet": ("IfcOutlet", "AUDIOVISUALOUTLET", (0.08, 0.045, 0.08), 0.30, "TV"),
    "wifi_point": ("IfcCommunicationsAppliance", "ROUTER", (0.18, 0.18, 0.04), 2.50, "DATA"),
    "telecom_cabinet": ("IfcCommunicationsAppliance", "USERDEFINED", (0.40, 0.12, 0.50), 1.50, "DATA"),
    "intercom": ("IfcCommunicationsAppliance", "USERDEFINED", (0.16, 0.04, 0.20), 1.40, "COMMUNICATION"),
    "door_station": ("IfcCommunicationsAppliance", "USERDEFINED", (0.12, 0.05, 0.22), 1.40, "COMMUNICATION"),
})
OBJECT_TYPES.update(telecom_cabinet="TELECOMCABINET", intercom="INTERCOM", door_station="DOORSTATION")
PANEL = 0.595               # m: a ceiling panel's side (coverings.add_light)
SYMBOL = 2.0                # mm on paper: a point's symbol's size (its radius)


def point_symbol(kind, back, angle, mm):
    """(0.143) A point's plan symbol, in front of the wall where it is: ([(a, b) lines (2,)], [filled polygons]) —
    mm: metres in the model per mm on paper. An outlet: a half circle against the wall, a stroke out (two for a
    double, a bar for one over the counter); a data outlet: a triangle; a switch: a small circle and a slanted
    stroke (two strokes: two-way); the board: a filled rectangle; a junction box: a square with a cross. (0.725) A light
    in a ceiling, round its middle: a panel — its own square — or a downlight — a circle —, with a cross."""
    m = fixture_frame(np.asarray(back, dtype=float), angle)
    o, x, y = m[:2, 3], m[:2, 0], m[:2, 1]
    r = SYMBOL * mm
    p = lambda u, v: o + x * u + y * v           # noqa: E731  (u along the wall, v out of it)
    lines, solids = [], []
    if kind.startswith("outlet"):
        arc = [p(r * math.cos(a), r * math.sin(a)) for a in np.linspace(0.0, math.pi, 13)]
        lines += list(zip(arc, arc[1:])) + [(p(-r, 0.0), p(r, 0.0))]
        strokes = (-0.35, 0.35) if kind == "outlet_double" else (0.0,)
        lines += [(p(r * s, r * math.sqrt(1 - s * s)), p(r * s * 1.6, r * 1.9)) for s in strokes]
        if kind == "outlet_counter":
            lines.append((p(-r * 0.7, r * 1.9), p(r * 0.7, r * 1.9)))
    elif kind == "data_outlet":
        tri = [p(-r, 0.0), p(r, 0.0), p(0.0, r * 1.6)]
        lines += list(zip(tri, tri[1:] + tri[:1]))
    elif kind.startswith("switch"):
        c, k = p(0.0, r * 0.6), r * 0.45
        ring = [c + (x * math.cos(a) + y * math.sin(a)) * k for a in np.linspace(0.0, 2 * math.pi, 17)]
        lines += list(zip(ring, ring[1:]))
        tip = c + (x * 0.6 + y * 0.8) * r * 2.0
        lines.append((c + (x * 0.6 + y * 0.8) * k, tip))
        lines.append((tip, tip + x * r * 0.5))
        if kind == "switch_two_way":
            other = c + (-x * 0.6 + y * 0.8) * r * 2.0
            lines += [(c + (-x * 0.6 + y * 0.8) * k, other), (other, other - x * r * 0.5)]
    elif kind == "board":
        w = POINTS["board"][2][0] / 2
        solids.append([p(-w, 0.0), p(w, 0.0), p(w, r), p(-w, r)])
    elif kind == "junction_box":
        q = [p(-r * 0.6, 0.0), p(r * 0.6, 0.0), p(r * 0.6, r * 1.2), p(-r * 0.6, r * 1.2)]
        lines += list(zip(q, q[1:] + q[:1])) + [(q[0], q[2]), (q[1], q[3])]
    elif kind.startswith("light"):                      # (0.725)
        if kind == "light_panel":
            h = max(PANEL / 2, r)
            edge, tips = [p(-h, -h), p(h, -h), p(h, h), p(-h, h)], h
            lines += list(zip(edge, edge[1:] + edge[:1]))
        else:
            k = r * 1.25
            edge, tips = [p(k * math.cos(a), k * math.sin(a)) for a in np.linspace(0.0, 2 * math.pi, 17)], k * math.sqrt(0.5)
            lines += list(zip(edge, edge[1:]))
        lines += [(p(-tips, -tips), p(tips, tips)), (p(-tips, tips), p(tips, -tips))]
    elif kind in FIRE:                                  # (0.641)
        _fire_symbol(kind, p, r, lines, solids)
    elif kind in TELECOM:                               # (0.733)
        _telecom_symbol(kind, p, r, lines, solids)
    return lines, solids


def _fire_symbol(kind, p, r, lines, solids):
    """(0.641) A fire equipment's plan symbol, in front of its wall (p(u, v): u along the wall, v out of it; r its
    size): an extinguisher — a circle with a filled triangle; a hose reel — a square with a circle in it; a call
    point — a square with a filled dot; a siren — a filled horn; a smoke detector — a circle with a zigzag; an
    emergency light — a rectangle, half of it filled; an exit sign — a rectangle with an arrow."""
    def ring(cu, cv, k, n=17):
        pts = [p(cu + k * math.cos(a), cv + k * math.sin(a)) for a in np.linspace(0.0, 2 * math.pi, n)]
        return list(zip(pts, pts[1:]))

    def box(u0, v0, u1, v1):
        q = [p(u0, v0), p(u1, v0), p(u1, v1), p(u0, v1)]
        return q, list(zip(q, q[1:] + q[:1]))

    if kind == "extinguisher":
        lines += ring(0.0, r, r)
        solids.append([p(-r * 0.55, r * 1.35), p(r * 0.55, r * 1.35), p(0.0, r * 0.4)])
    elif kind == "hose_reel":
        lines += box(-r, 0.0, r, 2 * r)[1] + ring(0.0, r, r * 0.7)
    elif kind == "alarm_button":
        lines += box(-r * 0.8, 0.0, r * 0.8, r * 1.6)[1]
        solids.append([p(r * 0.35 * math.cos(a), r * 0.8 + r * 0.35 * math.sin(a))
                       for a in np.linspace(0.0, 2 * math.pi, 13)[:-1]])
    elif kind == "siren":
        solids.append([p(-r * 0.3, 0.0), p(r * 0.3, 0.0), p(r, r * 1.6), p(-r, r * 1.6)])
        lines += [(p(-r, r * 1.6), p(r, r * 1.6))]
    elif kind == "smoke_detector":
        lines += ring(0.0, r, r)
        zig = [p(-r * 0.6, r), p(-r * 0.3, r * 1.35), p(0.0, r * 0.65), p(r * 0.3, r * 1.35), p(r * 0.6, r)]
        lines += list(zip(zig, zig[1:]))
    elif kind == "emergency_light":
        q, edges = box(-r * 1.3, 0.0, r * 1.3, r * 1.1)
        lines += edges
        solids.append([q[0], p(0.0, 0.0), p(0.0, r * 1.1), q[3]])
    elif kind == "exit_sign":
        lines += box(-r * 1.4, 0.0, r * 1.4, r * 1.1)[1]
        lines += [(p(-r * 0.9, r * 0.55), p(r * 0.9, r * 0.55)), (p(r * 0.9, r * 0.55), p(r * 0.45, r * 0.85)),
                  (p(r * 0.9, r * 0.55), p(r * 0.45, r * 0.25))]


def _telecom_symbol(kind, p, r, lines, solids):
    """(0.733) A telecommunications point's plan symbol, in front of its wall: a television's outlet — the data outlet's
    triangle with an aerial —, a Wi-Fi access point — a dot and two waves —, a cabinet — a rectangle, half of it filled across
    —, an intercom — a square with a circle in it —, its door station — the same with a dot."""
    def ring(cu, cv, k, a0=0.0, a1=2 * math.pi, n=17):
        pts = [p(cu + k * math.cos(a), cv + k * math.sin(a)) for a in np.linspace(a0, a1, n)]
        return list(zip(pts, pts[1:]))

    if kind == "tv_outlet":
        tri = [p(-r, 0.0), p(r, 0.0), p(0.0, r * 1.6)]
        lines += list(zip(tri, tri[1:] + tri[:1]))
        lines += [(p(0.0, r * 1.6), p(-r * 0.6, r * 2.4)), (p(0.0, r * 1.6), p(r * 0.6, r * 2.4))]
    elif kind == "wifi_point":
        solids.append([a for a, _b in ring(0.0, 0.0, r * 0.3, n=13)])
        lines += ring(0.0, 0.0, r * 0.8, math.pi / 4, 3 * math.pi / 4, 7) + ring(0.0, 0.0, r * 1.3, math.pi / 4, 3 * math.pi / 4, 9)
        lines += ring(0.0, 0.0, r * 0.8, -3 * math.pi / 4, -math.pi / 4, 7) + ring(0.0, 0.0, r * 1.3, -3 * math.pi / 4, -math.pi / 4, 9)
    elif kind == "telecom_cabinet":
        w = POINTS[kind][2][0] / 2
        q = [p(-w, 0.0), p(w, 0.0), p(w, r), p(-w, r)]
        lines += list(zip(q, q[1:] + q[:1]))
        solids.append([q[0], q[1], q[2]])
    else:
        q = [p(-r * 0.8, 0.0), p(r * 0.8, 0.0), p(r * 0.8, r * 1.6), p(-r * 0.8, r * 1.6)]
        lines += list(zip(q, q[1:] + q[:1])) + ring(0.0, r * 0.8, r * 0.5)
        if kind == "door_station":
            solids.append([a for a, _b in ring(0.0, r * 0.8, r * 0.22, n=13)])


class ElectricalMixin:
    def add_point(self, back, angle, kind, name, storey=None, height=None):
        """An electrical point of this kind, the middle of its back at `back` (3,: at its floor), its X along
        `angle` degrees, its middle `height` over the floor (None: its usual): its box and its port. Returns it."""
        f, u = self.file, 1.0 / self.unit_scale
        cls, predefined, (w, d, h), usual, system = POINTS[kind]
        height = usual if height is None else float(height)
        point = api.root.create_entity(f, ifc_class=cls, name=name, predefined_type=predefined)
        if kind in OBJECT_TYPES:                        # (0.641: what a USERDEFINED one is)
            point.ObjectType = OBJECT_TYPES[kind]
        m = fixture_frame(np.asarray(back, dtype=float), angle)
        self._place(point, m)
        centre = f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, float(d / 2 * u))), None)
        box = f.createIfcExtrudedAreaSolid(
            f.createIfcRectangleProfileDef("AREA", None, centre, float(w * u), float(d * u)),
            f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, float((height - h / 2) * u))), None, None),
            f.createIfcDirection((0.0, 0.0, 1.0)), float(h * u))
        api.geometry.assign_representation(f, product=point, representation=f.createIfcShapeRepresentation(
            self.body, self.body.ContextIdentifier, "SweptSolid", [box]))
        container = self.storey(storey) if storey is not None else self.storey_at(float(back[2]))
        api.spatial.assign_container(f, products=[point], relating_structure=container)
        self._mark(point, "electrical")
        self._set_params(point, {"Ponto": kind, "Angulo": float(angle), "Altura": height})
        if system is None:                              # (0.641: an extinguisher, a sign… — no cable)
            return point
        port = api.system.add_port(f, element=point)
        port.Name, port.PredefinedType, port.SystemType = "cable", "CABLE", system
        port.FlowDirection = "SOURCE" if kind == "board" else "SINK"
        at = m[:3, 3] + m[:3, 2] * height
        self._place(port, self._port_frame(at, -m[:3, 1], None))
        return point

    def point_params(self, guid):
        """{kind, the middle of its back (3,: at the floor), its angle (degrees), its height} of an electrical point."""
        e = self.by_guid(guid)
        p = self._params(e)
        m = self._placement_si(e)
        kind = p.get("Ponto") or "outlet"
        return {"kind": kind, "back": m[:3, 3].copy(), "angle": angle_of(float(p.get("Angulo") or 0.0), m),
                "height": float(p.get("Altura") or POINTS.get(kind, POINTS["outlet"])[3])}

    def tagged(self, tag, storey=None, classes=("IfcOutlet", "IfcSwitchingDevice", "IfcLightFixture", "IfcJunctionBox")):
        """(0.145) The GlobalIds of the elements of these classes (the points and lights; 0.148: the pipes too)
        proposed with this tag (on a storey, or all)."""
        out = []
        for cls in classes:
            for e in self.file.by_type(cls):
                if self._params(e).get("Proposta") == tag and (storey is None or self.storey_of(e.GlobalId) == storey):
                    out.append(e.GlobalId)
        return out

    def point_symbols(self, guids):
        """{GlobalId: (kind, back (3,), angle)} of the electrical points among `guids` — their plan symbols; (0.725) and of
        the ceilings' lights ("light_panel", "light_downlight"), their middle."""
        out = {}
        for g in guids:
            made = self.kind_of(g)
            if made == "electrical":
                pp = self.point_params(g)
                out[g] = (pp["kind"], pp["back"], pp["angle"])
            elif made == "light":
                e = self.by_guid(g)
                m = self._placement_si(e)
                out[g] = ("light_" + (self._params(e).get("Luminaria") or "panel"), m[:3, 3].copy(),
                          math.degrees(math.atan2(m[1, 0], m[0, 0])))
        return out
