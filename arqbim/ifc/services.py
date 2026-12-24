"""Pipes and ducts joined (0.74): their ports (IfcDistributionPort, one at each end) and the bends
(IfcPipeFitting / IfcDuctFitting, BEND) made where one segment goes on from another at an angle.

A bend is the segment's own section swept round a centre line of radius R (one diameter, or the duct's
width) — an IfcRevolvedAreaSolid — and the two segments stop where it starts and ends (R·tan(θ/2)
before the corner). Its ports are connected to theirs (IfcRelConnectsPorts); two segments in line are
connected port to port, with no fitting.

0.137: a branch that ends on (or starts from) the middle of another — a pipe, a stack — splits it there and a
tee (JUNCTION) is put in: a short piece of the main, in line with it, and a stub along the branch, three ports.
Two segments in line of different sizes get a reducer (TRANSITION) between them: a cone (an
IfcExtrudedAreaSolidTapered) for pipes, a faceted solid for ducts.

0.737: a drain does not turn by a bend of 90°. It turns by two bends of 45° (each half of its turn) with a short straight
piece between them — an elbow (join_run): what goes down it is not stopped, and a rod goes through."""

import math

import numpy as np

import ifcopenshell.api as api
import ifcopenshell.api.system  # noqa: F401
import ifcopenshell.util.element

from ..core import classify
from .systems import SYSTEMS

FITTING = {"pipe": ("IfcPipeFitting", "IfcPipeFittingType", "Qto_PipeFittingBaseQuantities", "PIPE"),
           "duct": ("IfcDuctFitting", "IfcDuctFittingType", "Qto_DuctFittingBaseQuantities", "DUCT"),
           # (0.146) the electrical conduits: their fittings' quantities hold only a weight (none written)
           "conduit": ("IfcCableCarrierFitting", "IfcCableCarrierFittingType", None, "CABLECARRIER")}
SEGMENT = {"pipe": ("IfcPipeSegment", "Qto_PipeSegmentBaseQuantities"),
           "duct": ("IfcDuctSegment", "Qto_DuctSegmentBaseQuantities"),
           "conduit": ("IfcCableCarrierSegment", "Qto_CableCarrierSegmentBaseQuantities")}


def segment_qto(element):
    """The base quantities' name of a pipe's, a duct's or a conduit's class."""
    return next((q for cls, q in SEGMENT.values() if element.is_a(cls)), "Qto_PipeSegmentBaseQuantities")
IN_LINE_DEG = 1.0           # a turn smaller than this: the two segments simply go on, port to port
MAX_TURN_DEG = 170.0        # sharper than this: no bend can be made (left as two segments, connected)
_BEND_NAME = ("Curva", "Bend")
_TEE_NAME = ("Tê", "Tee")
_WYE_NAME = ("Forquilha", "Wye")                 # (0.200) a tee with its branch at 45° or so: a Y
WYE_DEG = 60.0              # a branch nearer the main's line than this: a wye (its own name and type)
_REDUCER_NAME = ("Redução", "Reducer")
COLLAR = 0.025              # m (0.137): a tee's main piece runs this far past the branch on each side, its stub
#                             this far past the main's side; a reducer is this long and more, by the sizes
MIN_PIECE = 0.05            # m: the shortest piece of pipe left beside a fitting
MIN_BRANCH_DEG = 15.0       # a branch nearer the main's line than this: no tee
LABELLED = 0.5              # m (0.635): a pipe this long in plan, or longer, has its diameter written beside it
# (0.737) the elbow a drain turns by
ELBOW = "CurvaDupla"        # the mark of the straight piece between its two bends (ArqSynth_Parametros)
GENTLE_DEG = 60.0           # a drain that turns more than this turns by an elbow: two bends, half of it each
STRAIGHT = 1.5              # the piece's length, in diameters (TO CONFIRM); each bend's radius is one
TIGHT = 0.52                # …with no room for that: a radius no less than this many diameters
LEAST_STRAIGHT = 0.02       # m: …a piece no shorter than this
SHORT = 0.02                # m: …and no less than this left of the pipes beside it


def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def elbow_takes(size, turn=math.pi / 2, radius=None, piece=None):
    """(0.737) m: how much an elbow takes of each pipe it joins, from the corner where their axes meet. size: the pipes'
    diameter, turn: radians; radius, piece: its bends' and the straight piece's length (None: as they are to be)."""
    half = turn / 2
    radius, piece = size if radius is None else radius, STRAIGHT * size if piece is None else piece
    return piece / (2 * math.cos(half)) + radius * math.tan(half / 2) * (1 + 1 / math.cos(half))


def elbow_round(size, clear):
    """(0.737) m: how far from an obstacle's sides the axis of a drain that turns round its corner goes, for its elbow — which
    cuts that corner — to stay `clear` of it."""
    return (elbow_takes(size) / math.sqrt(2) + size / 2 + clear) / math.sqrt(2)


def elbow_most(size, away):
    """(0.737) m: the most an elbow may take of each pipe where the corner it cuts goes round an obstacle whose sides are `away`
    from the pipes' axes: 1 cm clear of it."""
    return (away * math.sqrt(2) - size / 2 - 0.01) * math.sqrt(2)


def elbow(size, turn, room, tight):
    """(0.737) (the radius of an elbow's two bends, the straight piece between them, what it takes of each pipe) for pipes
    of diameter `size` (m) that turn `turn` (radians), or None. room: m of each pipe it may take; when it does not go in as
    it should, it is made smaller, to go in `tight`."""
    radius, piece = size, STRAIGHT * size
    if elbow_takes(size, turn) > room:
        radius = size * min(max(tight / elbow_takes(size, turn), TIGHT), 1.0)
        piece = min((tight - elbow_takes(size, turn, radius, 0.0)) * 2 * math.cos(turn / 2), STRAIGHT * size)
        if piece < LEAST_STRAIGHT:
            return None
    return radius, piece, elbow_takes(size, turn, radius, piece)


class ServicesMixin:
    # ------------------------------------------------------------ ports

    def _port_frame(self, at, direction, x_hint=None):
        """A port's placement: at a segment's end, its Z along the flow (0.136: in any direction)."""
        at = np.asarray(at, dtype=float)
        return classify.segment_placement(at, at + _unit(direction), x_hint)[0]

    def _across(self, guid):
        """A segment's (or bend's) X: across it, level — for a vertical one, the way its section is turned."""
        m = self._placement_si(self.by_guid(guid))
        return m[:3, 0] / np.linalg.norm(m[:3, 0])

    def add_segment_ports(self, element, kind):
        """A segment's two ports (0.74): the first at its start (flow in), the second at its end (out)."""
        start, end, _z = self.segment_params(element.GlobalId)
        d, x = end - start, self._across(element.GlobalId)
        for name, at, flow in (("1", start, "SINK"), ("2", end, "SOURCE")):
            port = api.system.add_port(self.file, element=element)
            port.Name, port.FlowDirection = name, flow
            port.PredefinedType = FITTING[kind][3]
            self._place(port, self._port_frame(at, d, x))

    def ports(self, guid):
        """The ports of a distribution element, the one nearest its start (its placement's origin) first."""
        e = self.by_guid(guid)
        found = [o for rel in (getattr(e, "IsNestedBy", None) or ()) for o in rel.RelatedObjects
                 if o.is_a("IfcDistributionPort")]
        origin = self._placement_si(e)[:3, 3]
        return sorted(found, key=lambda p: float(np.linalg.norm(self._placement_si(p)[:3, 3] - origin)))

    @staticmethod
    def ports_of(element):
        """(0.752) An element's ports as they come, when which is first does not matter: none is placed."""
        return [o for rel in getattr(element, "IsNestedBy", None) or () for o in rel.RelatedObjects if o.is_a("IfcDistributionPort")]

    def update_segment_ports(self, guid):
        """After a segment changed length or place: its ports at its two ends again."""
        ports = self.ports(guid)
        if len(ports) != 2:
            return
        start, end, _z = self.segment_params(guid)
        x = self._across(guid)
        for port, at in zip(ports, (start, end)):
            self._place(port, self._port_frame(at, end - start, x))

    def connected(self, port):
        """The port this one is connected to, or None."""
        for rel in list(getattr(port, "ConnectedTo", None) or ()) + list(getattr(port, "ConnectedFrom", None) or ()):
            other = rel.RelatedPort if rel.RelatingPort == port else rel.RelatingPort
            return other
        return None

    def connections(self, guid):
        """What each port of a pipe / duct / bend is connected to: [name of that element, or None (free)],
        start first (0.74, the Properties panel)."""
        out = []
        for port in self.ports(guid):
            other = self.connected(port)
            owner = None
            if other is not None:
                for rel in getattr(other, "Nests", None) or ():
                    owner = rel.RelatingObject
            out.append((owner.Name or owner.is_a()) if owner is not None else None)
        return out

    def owner_of(self, port):
        for rel in getattr(port, "Nests", None) or ():
            return rel.RelatingObject
        return None

    def run(self, guid, through=None):
        """The pipes / ducts / bends connected to `guid` (itself excluded): all of them, or only those
        reached through its port `through` (0: its start, 1: its end) — what goes along when it moves."""
        seen, out = {guid}, []
        ports = self.ports(guid)
        stack = [p for k, p in enumerate(ports) if through is None or k == through]
        while stack:
            other = self.connected(stack.pop())
            owner = self.owner_of(other) if other is not None else None
            if owner is None or owner.GlobalId in seen:
                continue
            seen.add(owner.GlobalId)
            out.append(owner.GlobalId)
            stack += [p for p in self.ports(owner.GlobalId) if p != other]
        return out

    def _connect(self, port1, port2):
        api.system.connect_port(self.file, port1=port1, port2=port2, direction="SOURCE")

    # ------------------------------------------------------------ bends

    def _fitting_type(self, segment, kind, lang, predefined="BEND", word=_BEND_NAME):
        """The bend's type for a segment's type ("Curva — Tubo PVC Ø50"), made once, with its material — or
        a tee's, a reducer's (0.137: predefined JUNCTION / TRANSITION)."""
        seg_type = ifcopenshell.util.element.get_type(segment)
        name = "{} — {}".format(word[0 if lang == "pt" else 1], seg_type.Name if seg_type else "")
        _cls, type_class, _qto, _port = FITTING[kind]
        for t in self.file.by_type(type_class):
            if t.Name == name:
                return t
        type_ = api.root.create_entity(self.file, ifc_class=type_class, name=name, predefined_type=predefined)
        material = ifcopenshell.util.element.get_material(segment, should_skip_usage=True)
        if material is not None and material.is_a("IfcMaterialProfileSet"):
            material = material.MaterialProfiles[0].Material
        if material is not None:
            api.material.assign_material(self.file, products=[type_], type="IfcMaterial", material=material)
        return type_

    def join_segments(self, first, second, lang="pt", most=None, leave=MIN_PIECE):
        """`second` goes on from where `first` ends (0.74): in line, their ports are connected; at an angle, a
        bend is put in the corner (both made shorter to meet it) and connected to both — in any direction
        (0.136: up or down a riser, along a slope). Returns the bend's GlobalId, or None. (0.750) most: m, the most the bend
        may take of each; leave: m, what is left of the shorter one."""
        kind = self.kind_of(first)
        if kind not in FITTING or self.kind_of(second) != kind:
            return None
        e1, e2 = self.by_guid(first), self.by_guid(second)
        s1, end1, _z = self.segment_params(first)
        s2, end2, _z2 = self.segment_params(second)
        d1, d2 = _unit(end1 - s1), _unit(end2 - s2)
        ports1, ports2 = self.ports(first), self.ports(second)
        turn = math.degrees(math.acos(float(np.clip(np.dot(d1, d2), -1.0, 1.0))))
        same = ifcopenshell.util.element.get_type(e1) == ifcopenshell.util.element.get_type(e2)
        if turn < IN_LINE_DEG and not same:                         # (0.137) in line, another size: a reducer
            made = self.add_reducer(first, second, lang)
            if made is not None:
                return made
        if turn < IN_LINE_DEG or turn > MAX_TURN_DEG or not same:   # (another size: no bend of ours fits)
            if len(ports1) == 2 and len(ports2) == 2:
                self._connect(ports1[1], ports2[0])
            return None
        profile = ifcopenshell.util.element.get_material(e1, should_skip_usage=True).MaterialProfiles[0].Profile
        s = self.unit_scale
        size = 2 * profile.Radius * s if profile.is_a("IfcCircleProfileDef") else profile.XDim * s
        theta = math.radians(turn)
        radius = size                              # the bend's centre line: one diameter / the duct's width
        len1, len2 = float(np.linalg.norm(end1 - s1)), float(np.linalg.norm(end2 - s2))
        room = min(len1, len2) - leave
        room = room if most is None else min(room, most)
        if radius * math.tan(theta / 2) > room:
            radius = room / math.tan(theta / 2)
        if radius < size / 2:                      # too short for a bend: connected as they are
            if len(ports1) == 2 and len(ports2) == 2:
                self._connect(ports1[1], ports2[0])
            return None
        cut = radius * math.tan(theta / 2)
        corner = end1
        # the segments stop where the bend starts / ends (nothing is connected there yet: nothing else moves;
        # 0.138: a piece may be shorter than an edit may leave — a short riser's)
        self._set_length(first, len1 - cut)
        self._lie(second, corner + d2 * cut, end2)
        bend, bend_ports = self._add_bend(first, kind, lang, corner - d1 * cut, d1, d2, radius, self._across(first))
        if len(ports1) == 2 and len(ports2) == 2:
            self._connect(ports1[1], bend_ports[0])
            self._connect(bend_ports[1], ports2[0])
        return bend.GlobalId

    def _lie(self, guid, start, end):
        """A segment from start to end, both on its own line, the way it was."""
        element = self.by_guid(guid)
        matrix = self._placement_si(element)
        matrix[:3, 3] = start
        self._place(element, matrix)
        self._set_length(guid, float(np.linalg.norm(np.asarray(end, float) - np.asarray(start, float))))

    def _add_bend(self, model, kind, lang, start, d1, d2, radius, x1):
        """A bend of `model`'s type, section and storey, from `start` going d1 to where it goes d2, its centre line's
        radius `radius`; x1: its section's X, across d1. (it, its two ports)."""
        f, (cls, _type_class, _qto, port_type) = self.file, FITTING[kind]
        name = "{} {}".format(_BEND_NAME[0 if lang == "pt" else 1], len(f.by_type(cls)) + 1)
        bend = api.root.create_entity(f, ifc_class=cls, name=name, predefined_type="BEND")
        e = self.by_guid(model)
        api.type.assign_type(f, related_objects=[bend], relating_type=self._fitting_type(e, kind, lang))
        solid = f.createIfcRevolvedAreaSolid(
            self._profile(e), f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None), None, None)
        body = f.createIfcShapeRepresentation(self.body, "Body", "SweptSolid", [solid])
        api.geometry.assign_representation(f, product=bend, representation=body)
        self._place(bend, self._port_frame(start, d1, x1))
        api.spatial.assign_container(f, products=[bend], relating_structure=self.storey(self.storey_of(model)))
        self._mark(bend, "fitting")
        ports = []
        for k, flow in enumerate(("SINK", "SOURCE"), 1):
            port = api.system.add_port(f, element=bend)
            port.Name, port.FlowDirection, port.PredefinedType = str(k), flow, port_type
            ports.append(port)
        self._shape_bend(bend, solid, kind, ports, start, d1, d2, radius, x1)
        return bend, ports

    def _shape_bend(self, bend, solid, kind, ports, start, d1, d2, radius, x1):
        """A bend's body, place, ports and quantities: the section swept round its centre, from `start`, in its frame (X
        across, Y "up" of its section, Z along it): the centre is toward where it goes, square to where it comes from."""
        f, s, qto = self.file, self.unit_scale, FITTING[kind][2]
        u, profile = 1.0 / s, solid.SweptArea
        cos = float(np.dot(d2, d1))
        theta = math.acos(min(max(cos, -1.0), 1.0))
        y1 = np.cross(d1, x1)
        toward = _unit(d2 - cos * d1)
        nx, ny = float(np.dot(toward, x1)), float(np.dot(toward, y1))     # (level, turning left: (1, 0))
        solid.Axis = f.createIfcAxis1Placement(f.createIfcCartesianPoint((nx * radius * u, ny * radius * u, 0.0)),
                                               f.createIfcDirection((-ny, nx, 0.0)))
        solid.Angle = theta
        self._place(bend, self._port_frame(start, d1, x1))
        area = math.pi * (profile.Radius * s) ** 2 if profile.is_a("IfcCircleProfileDef") else profile.XDim * s * profile.YDim * s
        if qto:                                    # (a conduit's bend: none, 0.146)
            self._set_qto(bend, qto, {"Length": radius * theta * u, "GrossCrossSectionArea": area})
        cut = radius * math.tan(theta / 2)
        for port, at, d in zip(ports, (start, start + d1 * cut + d2 * cut), (d1, d2)):
            self._place(port, self._port_frame(at, d, x1))

    # ------------------------------------------------------------ (0.737) the elbows of the drains

    def is_drain(self, guid):
        """Whether a pipe is in a system that falls: sewage, waste water, rainwater."""
        key = self.system_of(guid)
        return key is not None and SYSTEMS[key][4]

    def join_run(self, first, second, lang="pt", drain=None, most=None):
        """(0.737) `second` goes on from where `first` ends, as join_segments has it — but a drain that turns more than
        GENTLE_DEG turns by an elbow: a bend of half the turn, a short straight piece, another bend. drain: whether they are
        drains (None: as their systems say); most: the most the elbow may take of each, when there is something to keep off.
        With no room for an elbow, one bend, as any other pipe. Returns the GlobalIds
        of what was put between the two, the way they go; an elbow is in the system of `first`, if it has one."""
        if drain is None:
            drain = self.is_drain(first) or self.is_drain(second)
        made = self._add_elbow(first, second, lang, most) if drain else []
        if not made:
            made = [g for g in (self.join_segments(first, second, lang),) if g]
        return made

    def _add_elbow(self, first, second, lang, most=None):
        if self.kind_of(first) != "pipe" or self.kind_of(second) != "pipe":
            return []
        e1, e2 = self.by_guid(first), self.by_guid(second)
        ports1, ports2 = self.ports(first), self.ports(second)
        if len(ports1) != 2 or len(ports2) != 2 or not self._profile(e1).is_a("IfcCircleProfileDef") \
                or ifcopenshell.util.element.get_type(e1) != ifcopenshell.util.element.get_type(e2):
            return []
        s1, end1, _z = self.segment_params(first)
        s2, end2, _z = self.segment_params(second)
        d1, d2 = _unit(end1 - s1), _unit(end2 - s2)
        turn = math.acos(float(np.clip(np.dot(d1, d2), -1.0, 1.0)))
        if not GENTLE_DEG < math.degrees(turn) <= MAX_TURN_DEG:
            return []
        rooms = []                                  # (an end that is still free will be joined too: half is left for that)
        for far, length in ((ports1[0], float(np.linalg.norm(end1 - s1))), (ports2[1], float(np.linalg.norm(end2 - s2)))):
            share = 1.0 if self.connected(far) is not None else 2.0
            rooms.append(((length - MIN_PIECE) / share, (length - SHORT) / share))
        if most is not None:
            rooms.append((most, most))
        found = elbow(max(self._size(e1)), turn, min(r[0] for r in rooms), min(r[1] for r in rooms))
        if found is None:
            return []
        radius, _long, takes = found
        way = _unit(d1 + d2)
        cut = radius * math.tan(turn / 4)           # (of each bend, on either side of where its two axes meet)
        a, b = end1 - d1 * (takes - cut), end1 + d2 * (takes - cut)
        x1 = self._across(first)
        piece = self._segment_like(first, a + way * cut, b - way * cut, lang)
        self._set_params(piece, {ELBOW: "1"})
        self._set_length(first, float(np.linalg.norm(end1 - s1)) - takes)
        self._lie(second, end1 + d2 * takes, end2)
        one, (p1, p2) = self._add_bend(first, "pipe", lang, end1 - d1 * takes, d1, way, radius, x1)
        other, (q1, q2) = self._add_bend(first, "pipe", lang, b - way * cut, way, d2, radius, self._across(piece.GlobalId))
        middle = self.ports(piece.GlobalId)
        for start, end in ((ports1[1], p1), (p2, middle[0]), (middle[1], q1), (q2, ports2[0])):
            self._connect(start, end)
        made = [one.GlobalId, piece.GlobalId, other.GlobalId]
        system = self.system_of(first)
        if system is not None:
            self.set_system(made, system, lang)
        return made

    def is_elbow(self, guid):
        """(0.737) Whether a pipe is the straight piece of an elbow: marked so, and with a bend at each end still."""
        e = self.by_guid(guid)
        if e is None or not e.is_a("IfcPipeSegment") or not self._params(e).get(ELBOW):
            return False
        return self._beside_elbow(guid) is not None

    def _beside_elbow(self, piece):
        """[(its bend, the pipe beyond it or None, whether that pipe's end is there — False: its start)] of an elbow's
        piece, its first end's first; None: a bend is missing."""
        out = []
        for port in self.ports(piece):
            other = self.connected(port)
            bend = self.owner_of(other) if other is not None else None
            if bend is None or not bend.is_a("IfcPipeFitting") or len(self.ports(bend.GlobalId)) != 2:
                return None
            on = next(p for p in self.ports(bend.GlobalId) if p != other)
            joined = self.connected(on)
            pipe = self.owner_of(joined) if joined is not None else None
            if pipe is None or not pipe.is_a("IfcPipeSegment"):
                out.append((bend.GlobalId, None, False))
                continue
            ends = self.ports(pipe.GlobalId)
            out.append((bend.GlobalId, pipe.GlobalId, len(ends) == 2 and ends[1] == joined))
        return out if len(out) == 2 else None

    def elbows_by(self, guids):
        """{the straight piece of an elbow: (the pipe before it, the pipe after it)} of the elbows these pipes are joined to."""
        out = {}
        for g in guids:
            for bend in self.fittings_of([g]):
                for port in self.ports(bend):
                    other = self.connected(port)
                    owner = self.owner_of(other) if other is not None else None
                    if owner is not None and owner.GlobalId != g and owner.GlobalId not in out and self.is_elbow(owner.GlobalId):
                        out[owner.GlobalId] = tuple(pipe for _bend, pipe, _end in self._beside_elbow(owner.GlobalId))
        return out

    def _refit_elbow(self, piece, touched):
        """An elbow whose bends are too tight for the pipes there are now made again for them, in the same corner: the pipes
        beside it stop where it starts and ends. False when they have no room."""
        beside = self._beside_elbow(piece)
        if beside is None or any(pipe is None for _bend, pipe, _end in beside):
            return False
        ways, far = [], []
        for (_bend, pipe, at_end), before in zip(beside, (True, False)):
            start, end, _z = self.segment_params(pipe)
            way = _unit(end - start)
            ways.append((start, way if at_end == before else -way))
            far.append(start if at_end else end)
        (p, d1), (q, d2) = ways
        dot = float(np.dot(d1, d2))
        turn = math.acos(min(max(dot, -1.0), 1.0))
        if not IN_LINE_DEG < math.degrees(turn) <= MAX_TURN_DEG:
            return False
        w = q - p                                   # (where the two lines meet — come nearest: the corner)
        corner = p + d1 * (float(np.dot(w, d1)) - dot * float(np.dot(w, d2))) / (1.0 - dot * dot)
        size = max(max(self._size(self.by_guid(g))) for g in (piece, beside[0][1], beside[1][1]))
        least = min(float(np.linalg.norm(corner - f)) for f in far)
        found = elbow(size, turn, least - MIN_PIECE, least - SHORT)
        if found is None:
            return False
        radius, _long, takes = found
        way, cut = _unit(d1 + d2), radius * math.tan(turn / 4)
        ends = corner - d1 * takes, corner + d2 * takes
        for (_bend, pipe, at_end), end, f in zip(beside, ends, far):
            self._lie(pipe, *((f, end) if at_end else (end, f)))
        a, b = corner - d1 * (takes - cut) + way * cut, corner + d2 * (takes - cut) - way * cut
        self._lie(piece, a, b)
        for (bend, _pipe, _end), comes, start, u, v in ((beside[0], beside[0][1], ends[0], d1, way), (beside[1], piece, b, way, d2)):
            e = self.by_guid(bend)
            body = next(i for rep in e.Representation.Representations for i in rep.Items if i.is_a("IfcRevolvedAreaSolid"))
            ports = sorted(self.ports(bend), key=lambda port: self.owner_of(self.connected(port)).GlobalId != comes)
            self._shape_bend(e, body, "pipe", ports, start, u, v, radius, self._across(comes))
        touched += [beside[0][1], beside[1][1], piece, beside[0][0], beside[1][0]]
        return True

    # ------------------------------------------------------------ tees and reducers (0.137)

    def _profile(self, element):
        return ifcopenshell.util.element.get_material(element, should_skip_usage=True).MaterialProfiles[0].Profile

    def _size(self, element):
        """(across, up) of a pipe's / duct's section in metres (a pipe: its diameter both)."""
        profile, s = self._profile(element), self.unit_scale
        if profile.is_a("IfcCircleProfileDef"):
            return 2 * profile.Radius * s, 2 * profile.Radius * s
        return profile.XDim * s, profile.YDim * s

    def _set_length(self, guid, length):
        """A segment at this length, its start where it is — its body, quantities and ports; nothing else moves."""
        element = self.by_guid(guid)
        qto = segment_qto(element)
        self._set_profile_body(element, self._profile(element), float(length), qto)
        self.update_segment_ports(guid)

    def turn_segment(self, guid):
        """(0.732) A segment that starts from its other end: where it lies, what its ends are joined to and which way the
        flow goes through them stay as they were."""
        element, ports = self.by_guid(guid), self.ports(guid)
        start, end, _z = self.segment_params(guid)
        x = self._across(guid)
        self._place(element, classify.segment_placement(end, start, x)[0])
        x = self._across(guid)
        for port, at in zip(ports, (start, end)):
            self._place(port, self._port_frame(at, start - end, x))

    def _segment_like(self, model, start, end, lang):
        """A new segment of the same type, storey and kind as `model`, from start to end (3D), with its ports."""
        f, e = self.file, self.by_guid(model)
        kind = self.kind_of(model)
        type_ = ifcopenshell.util.element.get_type(e)
        cls = e.is_a()
        word = {"pipe": ("Tubo", "Pipe"), "duct": ("Conduta", "Duct"), "conduit": ("Tubo VD", "Conduit")}[kind]
        new = api.root.create_entity(f, ifc_class=cls, name="{} {}".format(word[0 if lang == "pt" else 1],
                                                                          len(f.by_type(cls)) + 1))
        api.type.assign_type(f, related_objects=[new], relating_type=type_)
        qto = segment_qto(e)
        matrix, length = classify.segment_placement(start, end, self._across(model))
        self._set_profile_body(new, self._profile(e), length, qto)
        self._place(new, matrix)
        api.spatial.assign_container(f, products=[new], relating_structure=self.storey(self.storey_of(model)))
        self._mark(new, kind)
        self.add_segment_ports(new, kind)
        from .edit import PARAM_PSET
        for name, props in ifcopenshell.util.element.get_psets(e, psets_only=True, should_inherit=False).items():
            values = {k: v for k, v in props.items() if k != "id"}
            if name != PARAM_PSET and values:      # (what it had of its own: its phase, what was written on it)
                api.pset.edit_pset(f, pset=api.pset.add_pset(f, product=new, name=name), properties=values)
        return new

    def _new_fitting(self, model, kind, lang, predefined, word, items, rep_type, frame, ports, qto_values):
        """A fitting (a tee, a reducer) of `model`'s storey: its body (items, in its frame), its ports [(at, way,
        flow)], its quantities. Returns (it, its ports)."""
        f = self.file
        cls, _type_class, qto, port_type = FITTING[kind]
        label = word[0 if lang == "pt" else 1]
        fitting = api.root.create_entity(f, ifc_class=cls, name="{} {}".format(
            label, len([e for e in f.by_type(cls) if ifcopenshell.util.element.get_predefined_type(e) == predefined
                        and (e.Name or "").startswith(label + " ")]) + 1),     # (0.200: tees and wyes each numbered)
            predefined_type=predefined)
        api.type.assign_type(f, related_objects=[fitting],
                             relating_type=self._fitting_type(self.by_guid(model), kind, lang, predefined, word))
        body = f.createIfcShapeRepresentation(self.body, "Body", rep_type, items)
        api.geometry.assign_representation(f, product=fitting, representation=body)
        self._place(fitting, frame)
        api.spatial.assign_container(f, products=[fitting], relating_structure=self.storey(self.storey_of(model)))
        if qto:
            self._set_qto(fitting, qto, qto_values)
        self._mark(fitting, "fitting")
        made = []
        x = frame[:3, 0]
        for k, (at, way, flow) in enumerate(ports, 1):
            port = api.system.add_port(f, element=fitting)
            port.Name, port.FlowDirection, port.PredefinedType = str(k), flow, port_type
            self._place(port, self._port_frame(at, way, x))
            made.append(port)
        return fitting, made

    def on_axis(self, point, kind, reach, z=None, leave=()):
        """(0.137) A pipe / duct of this kind whose axis passes within `reach` of `point` in plan, with room for a
        tee there (away from its ends): (its GlobalId, the point on its axis (3,): where a level or sloped one
        passes, at its height there; a vertical one at the height z, inside it) — or None. leave: GlobalIds not
        to take (the one being drawn from)."""
        cls = SEGMENT[kind][0]
        p = np.asarray(point, dtype=float)[:2]
        best = None
        for e in self.file.by_type(cls):
            g = e.GlobalId
            if g in leave or self.kind_of(g) != kind:
                continue
            s, end, _z = self.segment_params(g)
            d = end - s
            length, run = float(np.linalg.norm(d)), float(np.linalg.norm(d[:2]))
            margin = max(self._size(e)) + 2 * COLLAR + MIN_PIECE
            if run < 1e-6:                                         # a stack: at the height asked
                gap = float(np.linalg.norm(s[:2] - p))
                lo, hi = sorted((float(s[2]), float(end[2])))
                if z is None or gap > reach or not lo + margin <= z <= hi - margin:
                    continue
                q = np.array((s[0], s[1], float(z)))
            else:
                k = float(np.dot(p - s[:2], d[:2])) / run ** 2       # (how far along, 0 → 1)
                if k * length < margin or (1.0 - k) * length < margin:
                    continue
                q = s + d * k
                gap = float(np.linalg.norm(q[:2] - p))
                if gap > reach:
                    continue
            if best is None or gap < best[0]:
                best = (gap, g, q)
        return None if best is None else (best[1], best[2])

    def split_segment(self, guid, at, lang="pt"):
        """(0.723) A segment in two, `at` metres from its start, one going on from the other: the second's GlobalId. Its
        system and what it was joined to at each end are kept."""
        start, end, _z = self.segment_params(guid)
        way = _unit(end - start)
        ports = self.ports(guid)
        after = self.connected(ports[1]) if len(ports) == 2 else None
        if after is not None:
            api.system.disconnect_port(self.file, port=ports[1])
        self._set_length(guid, float(at))
        rest = self._segment_like(guid, start + way * float(at), end, lang)
        ports, others = self.ports(guid), self.ports(rest.GlobalId)
        if len(ports) == 2:
            self._connect(ports[1], others[0])
        if after is not None:
            self._connect(others[1], after)
        system = self.system_of(guid)
        if system is not None:
            self.set_system([rest.GlobalId], system, lang)
        return rest.GlobalId

    def add_tee(self, main, branch, lang="pt"):
        """(0.137) `branch` ends on `main`'s axis (or starts from it): `main` is split there and a tee put in —
        a piece in line with it and a stub along the branch —, the branch made shorter to meet it, all connected:
        flowing from the branch into the main when it ends on it (drainage), out of it when it starts on it
        (supply). Returns the tee's GlobalId, or None (no room, or nearly in line)."""
        kind = self.kind_of(main)
        if kind not in FITTING or self.kind_of(branch) != kind:
            return None
        em, eb = self.by_guid(main), self.by_guid(branch)
        sm, endm, _z = self.segment_params(main)
        sb, endb, _z = self.segment_params(branch)
        dm = _unit(endm - sm)
        length = float(np.linalg.norm(endm - sm))
        feet = [(float(np.dot(q - sm, dm)), q) for q in (endb, sb)]
        gaps = [float(np.linalg.norm(sm + dm * k - q)) for k, q in feet]
        into = gaps[0] <= gaps[1]                                   # (the branch ends on it)
        k = feet[0][0] if into else feet[1][0]
        at = sm + dm * k
        out = _unit((sb - endb) if into else (endb - sb))           # from the main out along the branch
        sine = float(np.linalg.norm(np.cross(out, dm)))
        if sine < math.sin(math.radians(MIN_BRANCH_DEG)):
            return None
        half = max(self._size(eb)) / 2 / sine + COLLAR              # half the tee's main piece
        stub = max(self._size(em)) / 2 / sine + COLLAR              # its stub, from the main's axis
        branch_length = float(np.linalg.norm(endb - sb))
        if k - half < MIN_PIECE or length - k - half < MIN_PIECE or branch_length - stub < MIN_PIECE:
            return None
        ports_m = self.ports(main)
        after = self.connected(ports_m[1]) if len(ports_m) == 2 else None
        if after is not None:
            api.system.disconnect_port(self.file, port=ports_m[1])
        # the main: up to the tee, and a new piece after it to where it ended (its connection there kept)
        self._set_length(main, k - half)
        rest = self._segment_like(main, at + dm * half, endm, lang)
        if after is not None:
            self._connect(self.ports(rest.GlobalId)[1], after)
        # the branch: up to the stub's end
        if into:
            self._set_length(branch, branch_length - stub)
        else:
            m = self._placement_si(eb)
            m[:3, 3] += out * stub
            self._place(eb, m)
            self._set_length(branch, branch_length - stub)
        tee, (p1, p2, p3) = self._new_tee(main, branch, at, dm, out, half, stub, lang, ("SINK", "SOURCE", "SINK" if into else "SOURCE"), sine)
        self._connect(self.ports(main)[1], p1)
        self._connect(p2, self.ports(rest.GlobalId)[0])
        ports_b = self.ports(branch)
        if len(ports_b) == 2 and into:
            self._connect(ports_b[1], p3)
        elif len(ports_b) == 2:
            self._connect(p3, ports_b[0])
        system = self.system_of(main)                               # (0.141) the main's piece and its tee: its
        if system is not None:                                      # system (the branch keeps its own)
            self.set_system([rest.GlobalId, tee.GlobalId], system, lang)
        self._last_rest = rest.GlobalId                             # (0.148: what it split off the main)
        return tee.GlobalId

    def fork(self, main, one, other, lang="pt"):
        """(0.747) `main` ends where two others start, in one line, one each way: a tee there — its piece between the two, its stub along
        `main` —, the three made shorter to meet it, all connected. Returns the tee's GlobalId, or None (no room; not in line)."""
        kind = self.kind_of(main)
        if kind not in FITTING or self.kind_of(one) != kind or self.kind_of(other) != kind:
            return None
        (sm, at, _z), (_a, up, _z1), (_b, down, _z2) = (self.segment_params(g) for g in (main, one, other))
        way, back, out = _unit(up - at), _unit(down - at), _unit(sm - at)
        sine = float(np.linalg.norm(np.cross(out, way)))
        if float(np.dot(way, back)) > -math.cos(math.radians(IN_LINE_DEG)) or sine < math.sin(math.radians(MIN_BRANCH_DEG)):
            return None
        wide = max((one, other), key=lambda g: max(self._size(self.by_guid(g))))
        half = max(self._size(self.by_guid(main))) / 2 / sine + COLLAR
        stub = max(self._size(self.by_guid(wide))) / 2 / sine + COLLAR
        length = float(np.linalg.norm(at - sm))
        if length - stub < MIN_PIECE or min(float(np.linalg.norm(up - at)), float(np.linalg.norm(down - at))) - half < MIN_PIECE:
            return None
        self._set_length(main, length - stub)
        self._lie(one, at + way * half, up)
        self._lie(other, at + back * half, down)
        tee, ports = self._new_tee(wide, main, at, way, out, half, stub, lang, ("SOURCE", "SOURCE", "SINK"), sine)
        for port, mine in zip(ports, (self.ports(other)[0], self.ports(one)[0], self.ports(main)[1])):
            self._connect(*((mine, port) if port == ports[2] else (port, mine)))
        system = self.system_of(main)
        if system is not None:
            self.set_system([tee.GlobalId], system, lang)
        if self.storey_of(tee.GlobalId) != self.storey_of(main):    # (the two go on in other storeys)
            self.move_to_storey(tee.GlobalId, self.storey_of(main))
        return tee.GlobalId

    def _new_tee(self, main, branch, at, dm, out, half, stub, lang, flows, sine):
        """A tee's piece at `at`: `half` either way of it along dm, of the section of `main`, a stub `stub` long along `out`, of that of
        `branch`. flows: its three ports' (before it along dm, after it, the stub's). (it, its three ports)"""
        em, eb, kind = self.by_guid(main), self.by_guid(branch), self.kind_of(main)
        # its frame the main's at that point; a piece of the main, a stub of the branch
        f, u = self.file, 1.0 / self.unit_scale
        x = self._across(main)
        frame = self._port_frame(at, dm, x)
        rot = frame[:3, :3]
        piece = f.createIfcExtrudedAreaSolid(
            self._profile(em), f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, -half * u)), None, None),
            f.createIfcDirection((0.0, 0.0, 1.0)), 2 * half * u)
        stub_frame = self._port_frame(at, out, self._across(branch))
        z_local, x_local = rot.T @ stub_frame[:3, 2], rot.T @ stub_frame[:3, 0]
        arm = f.createIfcExtrudedAreaSolid(
            self._profile(eb), f.createIfcAxis2Placement3D(
                f.createIfcCartesianPoint((0.0, 0.0, 0.0)), f.createIfcDirection(tuple(float(c) for c in z_local)),
                f.createIfcDirection(tuple(float(c) for c in x_local))),
            f.createIfcDirection((0.0, 0.0, 1.0)), stub * u)
        w, h = self._size(em)
        area = math.pi * w * w / 4 if self._profile(em).is_a("IfcCircleProfileDef") else w * h
        word = _WYE_NAME if sine < math.sin(math.radians(WYE_DEG)) else _TEE_NAME
        return self._new_fitting(
            main, kind, lang, "JUNCTION", word, [piece, arm], "SweptSolid", frame,
            [(at - dm * half, dm, flows[0]), (at + dm * half, dm, flows[1]), (at + out * stub, out, flows[2])],
            {"Length": 2 * half * u, "GrossCrossSectionArea": area})          # (areas: m², as the bends')

    def add_reducer(self, first, second, lang="pt"):
        """(0.137) `second` goes on in line from `first` but is another size: a reducer between them — a cone for
        pipes, a faceted solid for ducts (both rectangular) —, the two made shorter to meet it, connected.
        Returns its GlobalId, or None (no room; a round and a rectangular duct)."""
        kind = self.kind_of(first)
        e1, e2 = self.by_guid(first), self.by_guid(second)
        p1, p2 = self._profile(e1), self._profile(e2)
        if p1.is_a() != p2.is_a():
            return None
        s1, end1, _z = self.segment_params(first)
        s2, end2, _z = self.segment_params(second)
        d = _unit(end1 - s1)
        (w1, h1), (w2, h2) = self._size(e1), self._size(e2)
        length = 1.5 * max(abs(w1 - w2), abs(h1 - h2)) + 2 * COLLAR
        len1, len2 = float(np.linalg.norm(end1 - s1)), float(np.linalg.norm(end2 - s2))
        if len1 - length / 2 < MIN_PIECE or len2 - length / 2 < MIN_PIECE:
            return None
        corner = end1.copy()
        self._set_length(first, len1 - length / 2)
        m2 = self._placement_si(e2)
        m2[:3, 3] += d * (length / 2)
        self._place(e2, m2)
        self._set_length(second, len2 - length / 2)
        start = corner - d * (length / 2)
        f, u = self.file, 1.0 / self.unit_scale
        frame = self._port_frame(start, d, self._across(first))
        origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None)
        if p1.is_a("IfcCircleProfileDef"):
            items = [f.createIfcExtrudedAreaSolidTapered(p1, origin, f.createIfcDirection((0.0, 0.0, 1.0)),
                                                         length * u, p2)]
            rep_type = "AdvancedSweptSolid"
        else:                                    # (a tapered rectangle: the kernel doubles a face — faceted instead)
            rings = [[(sx * w / 2 * u, sy * h / 2 * u, z * u) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                     for w, h, z in ((w1, h1, 0.0), (w2, h2, length))]
            pts = [[f.createIfcCartesianPoint(p) for p in ring] for ring in rings]
            faces = [pts[0][::-1], pts[1]] + [[pts[0][i], pts[0][(i + 1) % 4], pts[1][(i + 1) % 4], pts[1][i]]
                                              for i in range(4)]
            shell = f.createIfcClosedShell([f.createIfcFace([f.createIfcFaceOuterBound(f.createIfcPolyLoop(face), True)])
                                            for face in faces])
            items, rep_type = [f.createIfcFacetedBrep(shell)], "Brep"
        area = math.pi * w1 * w1 / 4 if p1.is_a("IfcCircleProfileDef") else w1 * h1
        reducer, (q1, q2) = self._new_fitting(
            first, kind, lang, "TRANSITION", _REDUCER_NAME, items, rep_type, frame,
            [(start, d, "SINK"), (start + d * length, d, "SOURCE")],
            {"Length": length * u, "GrossCrossSectionArea": area})
        ports1, ports2 = self.ports(first), self.ports(second)
        if len(ports1) == 2 and len(ports2) == 2:
            self._connect(ports1[1], q1)
            self._connect(q2, ports2[0])
        return reducer.GlobalId

    # ------------------------------------------------------------ (0.634) the fittings follow their pipes' size

    def fittings_of(self, guids):
        """The fittings (bends, tees, reducers) connected to these segments: their GlobalIds, each once."""
        out = []
        for g in guids:
            for port in self.ports(g):
                other = self.connected(port)
                owner = self.owner_of(other) if other is not None else None
                if owner is not None and self.kind_of(owner.GlobalId) == "fitting" and owner.GlobalId not in out:
                    out.append(owner.GlobalId)
        return out

    def _widen_bend(self, bend, solid, size, touched):
        """(0.724) A bend whose curve is too tight for a pipe of diameter `size` (m) given a wider one — one diameter, as
        join_segments makes it, or what the two pipes that come to it have room for —: they stop shorter, on their own
        lines, and its ends and connections go with them. False when they have no room. touched: the pipes made shorter
        are added to it."""
        s, u = self.unit_scale, 1.0 / self.unit_scale
        centre = np.array(solid.Axis.Location.Coordinates, dtype=float)
        radius = float(np.linalg.norm(centre)) * s
        half = math.tan(float(solid.Angle) / 2.0)
        if radius < 1e-9 or half < 1e-9:
            return False
        arms, room = [], size - radius
        for port in self.ports(bend.GlobalId):
            other = self.connected(port)
            owner = self.owner_of(other) if other is not None else None
            if owner is None or self.kind_of(owner.GlobalId) not in FITTING:
                return False
            ends = self.ports(owner.GlobalId)
            at_end = len(ends) == 2 and ends[1] == other
            start, end, _z = self.segment_params(owner.GlobalId)
            length = float(np.linalg.norm(end - start))
            far = self.connected(ends[0 if at_end else 1]) if len(ends) == 2 else None
            beyond = self.owner_of(far) if far is not None else None
            shared = beyond is not None and self.kind_of(beyond.GlobalId) == "fitting"      # (left some for that one)
            room = min(room, (length - MIN_PIECE) / (2.0 if shared else 1.0) / half)
            arms.append((port, owner, at_end, length, _unit(end - start)))
        wider = radius + room
        if len(arms) != 2 or size / 2.0 >= wider * 0.98:
            return False
        back = room * half                                  # how much shorter each pipe is
        frames = [self._placement_si(port) for port, *_rest in arms]
        for (_port, owner, at_end, length, way), frame in zip(arms, frames):
            away = way if at_end else -way                  # (towards the corner)
            frame[:3, 3] = frame[:3, 3] - away * back
            if not at_end:
                m = self._placement_si(owner)
                m[:3, 3] += way * back
                self._place(owner, m)
            self._set_length(owner.GlobalId, length - back)
            touched.append(owner.GlobalId)
        place = self._placement_si(bend)
        first = next(k for k, (port, *_rest) in enumerate(arms) if port.Name == "1")
        place[:3, 3] = frames[first][:3, 3]                 # (its body starts at its first end)
        self._place(bend, place)
        for (port, *_rest), frame in zip(arms, frames):
            self._place(port, frame)
        there = centre * wider / radius
        solid.Axis = self.file.createIfcAxis1Placement(
            self.file.createIfcCartesianPoint(tuple(float(v) for v in there)), solid.Axis.Axis)
        qto = FITTING[self.kind_of(arms[0][1].GlobalId)][2]
        if qto:
            self._set_qto(bend, qto, {"Length": wider * float(solid.Angle) * u,
                                      "GrossCrossSectionArea": math.pi * (size / 2.0) ** 2})
        return True

    def refit_fitting(self, guid, lang="pt", touched=None):
        """(0.634) A fitting's body given the sections its segments have NOW (a pipe sized again, or given another
        type): a bend that of the larger of its two pipes, a tee's main piece that of the larger of the main's two and
        its stub the branch's, a reducer's two ends each its pipe's — and its type the one of that pipe's («Curva —
        Tubo multicamada Ø16»). Its place, its ends and its connections stay — but for a bend whose curve is too tight
        for a larger pipe (0.724: it is given a wider one, its pipes a little shorter: added to `touched`; left as it is
        when they have no room). Returns True when it changed."""
        fitting = self.by_guid(guid)
        if fitting is None or not fitting.Representation:
            return False
        beside = {}
        for port in self.ports(guid):
            other = self.connected(port)
            owner = self.owner_of(other) if other is not None else None
            if owner is not None and self.kind_of(owner.GlobalId) in FITTING:
                beside[port.Name] = owner
        if not beside:
            return False

        def larger(*names):
            found = [beside[n] for n in names if n in beside]
            return max(found, key=lambda e: max(self._size(e))) if found else None

        items = self.fitting_items(fitting)                 # (0.739: its own, not its sockets)
        predefined = ifcopenshell.util.element.get_predefined_type(fitting)
        wanted = []                                         # (the item, its attribute, the segment whose section)
        lead = larger("1", "2")
        if predefined == "BEND" and len(items) == 1 and items[0].is_a("IfcRevolvedAreaSolid") and lead is not None:
            centre = np.array(items[0].Axis.Location.Coordinates, dtype=float) * self.unit_scale
            size = max(self._size(lead))
            if size / 2.0 >= float(np.linalg.norm(centre)) * 0.98:
                piece = next((e.GlobalId for e in beside.values() if self.is_elbow(e.GlobalId)), None)     # (0.737)
                into = touched if touched is not None else []
                if not self._profile(lead).is_a("IfcCircleProfileDef") or not (
                        self._refit_elbow(piece, into) if piece else self._widen_bend(fitting, items[0], size, into)):
                    return False                            # (its curve too tight for this pipe)
            wanted = [(items[0], "SweptArea", lead)]
        elif predefined == "JUNCTION" and len(items) == 2 and lead is not None:
            wanted = [(items[0], "SweptArea", lead), (items[1], "SweptArea", beside.get("3"))]
        elif predefined == "TRANSITION" and len(items) == 1 and items[0].is_a("IfcExtrudedAreaSolidTapered"):
            lead = beside.get("1") or lead
            wanted = [(items[0], "SweptArea", beside.get("1")), (items[0], "EndSweptArea", beside.get("2"))]
        changed = False
        for item, attribute, segment in wanted:
            if segment is None:
                continue
            profile = self._profile(segment)
            if getattr(item, attribute) != profile and getattr(item, attribute).is_a() == profile.is_a():
                setattr(item, attribute, profile)
                changed = True
        if changed and lead is not None:
            old = ifcopenshell.util.element.get_type(fitting)
            word = (old.Name or "").split(" — ")[0] if old is not None and old.Name else _BEND_NAME[0 if lang == "pt" else 1]
            type_ = self._fitting_type(lead, self.kind_of(lead.GlobalId), lang, predefined, (word, word))
            if type_ != old:
                api.type.assign_type(self.file, related_objects=[fitting], relating_type=type_)
        return changed

    def slopes(self, guids):
        """(0.136) {GlobalId: (its middle (3,), the way it falls in plan (2,), its slope, its radius)} of the pipes
        among `guids` that fall along them — a plan writes their slope (level and vertical ones: none; (0.737) nor the
        short piece of an elbow)."""
        out = {}
        for g in guids:
            if self.kind_of(g) != "pipe" or self.is_elbow(g):
                continue
            s, e, _z = self.segment_params(g)
            run = float(np.linalg.norm((e - s)[:2]))
            if run < 1e-6 or abs(float(s[2] - e[2])) / run < 1e-4:
                continue
            down = (e - s)[:2] / run * (1.0 if s[2] > e[2] else -1.0)
            profile = ifcopenshell.util.element.get_material(self.by_guid(g), should_skip_usage=True)
            profile = profile.MaterialProfiles[0].Profile
            r = (profile.Radius if profile.is_a("IfcCircleProfileDef") else profile.YDim / 2) * self.unit_scale
            out[g] = ((s + e) / 2, down, abs(float(s[2] - e[2])) / run, float(r))
        return out

    def round_size(self, element):
        """(0.636) The diameter (mm) of a round pipe, duct or conduit, of a fitting between them (its body's section)
        or of a gutter's downpipe — None for anything else (a rectangular duct too)."""
        kind = self.kind_of(element.GlobalId)
        profile = None
        if kind in FITTING:
            try:
                profile = self._profile(element)
            except (AttributeError, IndexError):
                profile = None
        elif kind == "fitting" and element.Representation:
            item = next((i for rep in element.Representation.Representations
                         if rep.RepresentationIdentifier == "Body" for i in rep.Items), None)
            profile = getattr(item, "SweptArea", None)
        elif kind == "downpipe":
            value = self._params(element).get("Diametro")
            return round(float(value) * 1000.0, 1) if value else None
        if profile is None or not profile.is_a("IfcCircleProfileDef"):
            return None
        return round(2.0 * float(profile.Radius) * self.unit_scale * 1000.0, 1)

    def pipe_sizes(self, guids):
        """(0.635) {GlobalId: (its middle (3,), its way in plan (2,) unit, its diameter in metres)} of the round pipes
        among `guids` that run along a plan for LABELLED metres or more (not the risers, not the short pieces between
        two fittings): where a plan writes their diameter."""
        out = {}
        for g in guids:
            if self.kind_of(g) != "pipe":
                continue
            s, e, _z = self.segment_params(g)
            run = float(np.linalg.norm((e - s)[:2]))
            if run < LABELLED:
                continue
            profile = self._profile(self.by_guid(g))
            if not profile.is_a("IfcCircleProfileDef"):
                continue
            out[g] = ((s + e) / 2, (e - s)[:2] / run, 2.0 * float(profile.Radius) * self.unit_scale)
        return out

    def free_end_near(self, point, kind, z_hint, reach):
        """(0.136) The free end of a pipe / duct of this kind within `reach` of `point` in plan, at whatever
        height (the one nearest `z_hint`): (its GlobalId, the end (3,)) — a run goes on from there, at its
        height, as in professional BIM programs — or None."""
        cls = SEGMENT[kind][0]
        p = np.asarray(point, dtype=float)[:2]
        best = None
        for e in self.file.by_type(cls):
            if self.kind_of(e.GlobalId) != kind:
                continue
            _s, end, _z = self.segment_params(e.GlobalId)
            gap = float(np.linalg.norm(end[:2] - p))
            if gap > reach:
                continue
            ports = self.ports(e.GlobalId)
            if len(ports) != 2 or self.connected(ports[1]) is not None:
                continue
            key = (abs(float(end[2]) - float(z_hint)), gap)
            if best is None or key < best[0]:
                best = (key, e.GlobalId, end)
        return None if best is None else (best[1], best[2])

    def segment_ending_at(self, point, kind, tol=1e-3):
        """A pipe / duct of this kind whose end is at `point` and whose end port is free — to go on from it."""
        cls = SEGMENT[kind][0]
        p = np.asarray(point, dtype=float)
        for e in self.file.by_type(cls):
            if self.kind_of(e.GlobalId) != kind:
                continue
            _s, end, _z = self.segment_params(e.GlobalId)
            if np.linalg.norm(end - p) < tol:
                ports = self.ports(e.GlobalId)
                if len(ports) == 2 and self.connected(ports[1]) is None:
                    return e.GlobalId
        return None
