"""(0.739) The networks' pieces with the shape of real ones, mixed into IfcModel (core/mep/pieces.py; docs/ARQSYNTH_AUTOMEP.md §7-O).

The fittings the program makes (services.py: bends, tees, wyes, reducers) keep their body as it was — the pipe's own section, which is what
the other parts of the program read — and get, after it, what holds the pipes that come to them: a socket, a sleeve or a flange at each
mouth, by the pipes' material and diameter (dress_fitting). Made again by itself whenever the fitting or a pipe joined to it changes, in the
same step (follow_pieces); a mouth joined to anything but a pipe has none.

The pieces that stand on a pipe — a shut-off valve, a check valve, a cleanout, a stack's cowl — do not cut it, as the gas tap does not
(gas.py): the network is read and worked out as it was. Each knows its pipe (Tubo) and goes with it: along when it moves, onto the piece it
is on when the pipe is cut in two, away when there is no pipe there any more.

ArqSynth_Parametros: on a fitting, Bolsas (how its mouths are, "ring|1:110.0x49.2|…"); on a piece, Elemento "pipe_piece", Peca (its kind),
Tubo (its pipe), Em (m along it), Diametro (mm), Sentido ("-1": the water goes against the pipe's way); on the building, PecasDetalhe: "1" the
fittings have their sockets, "0" they are plain, none yet: a project of before — all of its fittings get them with the first that changes."""

import json
import math

import numpy as np

import ifcopenshell.api as api
import ifcopenshell.util.element as ue

from ..core.mep import pieces as pc
from ..core.mep import reuse
from .systems import SYSTEMS

JOINTS = "Bolsas"
STAMP = "AutoPeca"                  # how the program put it (model/mep_pieces.py)
DETAIL = "PecasDetalhe"
KIND = "pipe_piece"
PIECE, PIPE, AGAINST, ALONG, SIZE = "Peca", "Tubo", "Sentido", "Em", "Diametro"
MAIN = {"BEND": 1, "JUNCTION": 2, "TRANSITION": 1}      # how many of its body's items are the fitting's own
# IFC class, predefined type, what it is when IFC has no word of its own for it
CLASSES = {pc.SHUTOFF: ("IfcValve", "ISOLATING", None), pc.ROOM: ("IfcValve", "STOPCOCK", None), pc.CHECK: ("IfcValve", "CHECK", None),
           pc.SAFETY: ("IfcValve", "PRESSURERELIEF", None), pc.METER: ("IfcFlowMeter", "WATERMETER", None),
           pc.CLEANOUT: ("IfcPipeFitting", "USERDEFINED", "CLEANOUT"), pc.COWL: ("IfcStackTerminal", "COWL", None)}
ON = 0.004                          # m: a piece this near a pipe's axis is on it
NEAR = 0.10                         # m: …one moved by hand goes onto the pipe this near
SHARE = 0.48                        # of a pipe between two fittings: the most a socket of each covers


def _ports(e):
    return [o for rel in (getattr(e, "IsNestedBy", None) or ()) for o in rel.RelatedObjects if o.is_a("IfcDistributionPort")]


def _floats(v):
    return tuple(float(c) for c in v)


class PiecesMixin:
    # ------------------------------------------------------------ what holds the pipes

    def pieces_detailed(self):
        """Whether the project's fittings have their sockets: True, False (asked to be plain), None (not said yet: a project of before)."""
        for b in self.file.by_type("IfcBuilding")[:1]:
            return {"1": True, "0": False}.get(self._params(b).get(DETAIL))
        return True

    def detail_pieces(self, on=True):
        """All the project's fittings given their sockets — or, on False, plain again —, and so those to come. Those that changed."""
        for b in self.file.by_type("IfcBuilding")[:1]:
            if self._params(b).get(DETAIL) != ("1" if on else "0"):
                self._set_params(b, {DETAIL: "1" if on else "0"})
        return [e.GlobalId for e in self.file.by_type("IfcFlowFitting") if self.kind_of(e.GlobalId) == "fitting" and self.dress_fitting(e.GlobalId, not on)]

    def _body_of(self, fitting):
        return next((r for r in (fitting.Representation.Representations if fitting.Representation else ())
                     if r.RepresentationIdentifier == "Body"), None)

    def fitting_items(self, fitting):
        """The items of a fitting's body that are its own — not its sockets: what refit_fitting, round_size and the elbows go by."""
        body = self._body_of(fitting)
        items = list(body.Items) if body is not None else []
        if len(items) > 1 and self._params(fitting).get(JOINTS):
            return items[:MAIN.get(ue.get_predefined_type(fitting), len(items))]
        return items

    def _material_of(self, segment):
        material = ue.get_material(segment, should_skip_usage=True)
        if material is not None and material.is_a("IfcMaterialProfileSet"):
            material = material.MaterialProfiles[0].Material
        return (getattr(material, "Name", None) or "", getattr(material, "Category", None) or "")

    def _sections(self, items, predefined):
        """{the mouth's place among the ports: its own section} of a fitting's items."""
        first = getattr(items[0], "SweptArea", None)
        if predefined == "TRANSITION":
            return {"1": first, "2": getattr(items[0], "EndSweptArea", None)}
        return {"1": first, "2": first, "3": getattr(items[1], "SweptArea", None) if len(items) > 1 else None}

    def fitting_mouths(self, guid):
        """[(the port's name, where it is, which way out of the fitting (its own axes, metres), how it holds its pipe, that pipe's (across,
        up), whether it is round, m of it that go in, the fitting's own radius there)] of one of the program's fittings, the mouths a pipe is
        joined to and the free ones."""
        e = self.by_guid(guid)
        predefined = ue.get_predefined_type(e)
        ports = _ports(e)
        items = self.fitting_items(e)
        if predefined not in MAIN or len(items) != MAIN[predefined] or len(ports) != (3 if predefined == "JUNCTION" else 2):
            return []
        s, frame = self.unit_scale, np.linalg.inv(self._placement_si(e))
        kind = "duct" if e.is_a("IfcDuctFitting") else "conduit" if e.is_a("IfcCableCarrierFitting") else "pipe"
        key = self.system_of(guid)
        falls = SYSTEMS[key][4] if key is not None else None
        places = [frame @ self._placement_si(p) for p in ports]
        own, out = self._sections(items, predefined), []
        for k, (port, place) in enumerate(zip(ports, places)):
            at, way = place[:3, 3], place[:3, 2] / np.linalg.norm(place[:3, 2])
            rest = np.mean([q[:3, 3] for j, q in enumerate(places) if j != k], axis=0)
            if float(np.dot(way, at - rest)) < 0:
                way = -way
            other = self.connected(port)
            pipe = self.owner_of(other) if other is not None else None
            section, material, length = own.get(port.Name), ("", ""), None
            if pipe is not None:
                if not pipe.is_a("IfcFlowSegment"):
                    continue
                try:
                    section, material = self._profile(pipe), self._material_of(pipe)
                except (AttributeError, IndexError):
                    pass
                a, b, _z = self.segment_params(pipe.GlobalId)
                length = float(np.linalg.norm(b - a))
                far = next((q for q in _ports(pipe) if q != other), None)
                beyond = self.connected(far) if far is not None else None
                shared = beyond is not None and self.owner_of(beyond).is_a("IfcFlowFitting")
                length = SHARE * length if shared else length - 0.005
            elif ue.get_type(e) is not None:
                material = self._material_of(ue.get_type(e))
            if section is None:
                continue
            is_round = section.is_a("IfcCircleProfileDef")
            size = (2 * section.Radius * s,) * 2 if is_round else (section.XDim * s, section.YDim * s)
            how = pc.joint(kind, *material, falls) if is_round else pc.FLANGE
            goes = pc.reach(how, size[0]) if is_round else pc.THICK
            goes = min(goes, length) if length is not None else goes
            if goes < pc.LEAST:
                continue
            body = own.get(port.Name)
            inner = body.Radius * s if body is not None and body.is_a("IfcCircleProfileDef") else size[0] / 2
            out.append((port.Name, at, way, how, size, is_round, goes, inner, place[:3, 0]))
        return out

    def _socket(self, mouth):
        """The solid of a mouth's socket or flange, in its fitting's axes."""
        f, u = self.file, 1.0 / self.unit_scale
        _name, at, way, how, size, is_round, goes, inner, across = mouth
        point = lambda p: f.createIfcCartesianPoint(_floats(p))                  # noqa: E731
        if not is_round:
            w, h = size
            profile = f.createIfcRectangleHollowProfileDef("AREA", None, None, (w + 2 * pc.LIP) * u, (h + 2 * pc.LIP) * u, pc.LIP * u)
            place = f.createIfcAxis2Placement3D(point((at - way * pc.THICK) * u), f.createIfcDirection(_floats(way)), f.createIfcDirection(_floats(across)))
            return f.createIfcExtrudedAreaSolid(profile, place, f.createIfcDirection((0.0, 0.0, 1.0)), 2 * pc.THICK * u)
        return self._turned_solid(pc.socket(how, size[0], goes, inner), at, way, across)

    def _turned_solid(self, outline, at, way, side):
        """[(radius, along)] turned round `way` from `at`, `side` its first radius."""
        f, u = self.file, 1.0 / self.unit_scale
        way, side = np.asarray(way, float), np.asarray(side, float)
        curve = f.createIfcPolyline([f.createIfcCartesianPoint((float(a * u), float(b * u))) for a, b in [*outline, outline[0]]])
        profile = f.createIfcArbitraryClosedProfileDef("AREA", None, curve)
        place = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(_floats(np.asarray(at, float) * u)), f.createIfcDirection(_floats(np.cross(side, way))),
                                            f.createIfcDirection(_floats(side)))
        axis = f.createIfcAxis1Placement(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), f.createIfcDirection((0.0, 1.0, 0.0)))
        return f.createIfcRevolvedAreaSolid(profile, place, axis, 2 * math.pi)

    def dress_fitting(self, guid, plain=False):
        """A fitting's sockets made for the pipes joined to it now. Whether anything of it changed."""
        e = self.by_guid(guid)
        body = self._body_of(e) if e is not None else None
        if body is None:
            return False
        mouths = [] if plain else self.fitting_mouths(guid)
        wanted = "|".join([mouths[0][3], *("{}:{}x{:.1f}".format(m[0], "x".join("{:.1f}".format(1000 * v) for v in (m[4][:1] if m[5] else m[4])), 1000 * m[6])
                                           for m in mouths)]) if mouths else ""
        # (where the mouths are: a bend turned another way, a tee's branch moved)
        wanted += "@" + ";".join(",".join("{:.4f}".format(v + 0.0) for v in (*m[1], *m[2])) for m in mouths) if mouths else ""
        if wanted == (self._params(e).get(JOINTS) or ""):
            return False
        items = list(body.Items)
        keep = self.fitting_items(e)
        old = items[len(keep):]
        new = [self._socket(m) for m in mouths]
        body.Items = keep + new
        for item in old:
            ue.remove_deep2(self.file, item)
        if keep[0].is_a("IfcFacetedBrep"):                          # (a duct's reducer: more than its shell)
            body.RepresentationType = "SolidModel" if new else "Brep"
        self._set_params(e, {JOINTS: wanted})
        return True

    def fitting_params(self, guid):
        """What a fitting of the program is: {form: "bend" | "tee" | "wye" | "reducer", angle (degrees: how much a bend turns, how far a branch
        is from the main's line), sizes (mm: [(diameter,) or (across, up)] of its mouths, the branch's last), joint (one of JOINTS; None: it
        is plain)}, or None."""
        e = self.by_guid(guid)
        if e is None or self.kind_of(guid) != "fitting":
            return None
        predefined, items = ue.get_predefined_type(e), self.fitting_items(e)
        if predefined not in MAIN or len(items) != MAIN[predefined]:
            return None
        form, angle, mm = {"BEND": "bend", "JUNCTION": "tee", "TRANSITION": "reducer"}[predefined], 0.0, 1000.0 * self.unit_scale
        if form == "bend":
            angle = math.degrees(float(getattr(items[0], "Angle", 0.0)))
        elif form == "tee":
            axis = getattr(getattr(items[1], "Position", None), "Axis", None)
            z = np.array(axis.DirectionRatios if axis is not None else (0.0, 0.0, 1.0), dtype=float)
            angle = math.degrees(math.acos(min(abs(float(z[2])) / float(np.linalg.norm(z)), 1.0)))
            form = "wye" if angle < 60.0 else "tee"
        sizes = []
        for name, section in sorted(self._sections(items, predefined).items()):
            if section is None:                                     # (a rectangular duct's reducer: as its pipes are)
                port = next((p for p in _ports(e) if p.Name == name), None)
                other = self.connected(port) if port is not None else None
                try:
                    section = self._profile(self.owner_of(other)) if other is not None else None
                except (AttributeError, IndexError):
                    section = None
            if section is None:
                continue
            sizes.append((round(2 * section.Radius * mm, 1),) if section.is_a("IfcCircleProfileDef") else (round(section.XDim * mm), round(section.YDim * mm)))
        if not sizes:
            return None
        raw = self._params(e).get(JOINTS) or ""
        return {"form": form, "angle": round(angle, 1), "sizes": sizes, "joint": raw.split("|", 1)[0] if "|" in raw else None}

    # ------------------------------------------------------------ what follows a change

    def follow_pieces(self, changed):
        """After pipes, ducts, conduits and their fittings were made or changed: the sockets of the fittings among them and beside them made
        again for what they join, the pieces that stand on those pipes put on them where they are now. Returns those that changed."""
        made, guids = set(self.made or ()), [g for g in dict.fromkeys([*changed, *(self.made or ())]) if isinstance(g, str)]
        fittings, touched = {}, False
        for g in guids:
            e = self.by_guid(g)
            if e is None or not e.is_a("IfcDistributionFlowElement"):
                touched = touched or e is None
                continue
            if e.is_a("IfcFlowFitting"):
                fittings[g] = e
            elif e.is_a("IfcFlowSegment"):
                touched = True
                for port in _ports(e):
                    other = self.connected(port)
                    owner = self.owner_of(other) if other is not None else None
                    if owner is not None and owner.is_a("IfcFlowFitting"):
                        fittings[owner.GlobalId] = owner
        out = []
        fittings = [g for g in fittings if self.kind_of(g) == "fitting"]
        if fittings:
            detailed = self.pieces_detailed()
            if detailed is None:                                    # (a project of before: all of them at once, not some)
                out += self.detail_pieces()
            else:
                out += [g for g in fittings if self.dress_fitting(g, not detailed)]
        out += self._follow_standing(set(guids), touched or bool(getattr(self, "removed_storeys", None)))
        return [g for g in out if g not in made]

    def _follow_standing(self, changed, touched):
        """The pieces that stand on a pipe: those moved by hand put on the pipe that is there; those whose pipe changed, or is gone, put
        where it is now — or taken away with it."""
        out = []
        for g in changed:
            e = self.by_guid(g)
            if e is not None and self.kind_of(g) == KIND:
                here = self._put_on_pipe(e, NEAR, self.by_guid(self._params(e).get(PIPE) or ""))
                if here is None and self._params(e).get(PIPE):      # (left away from any pipe: on its own)
                    self._set_params(e, {PIPE: ""})
                elif here:
                    out.append(g)
        if not touched:
            return out
        for e in self.pipe_pieces():
            pipe = self._params(e).get(PIPE)
            if not pipe or e.GlobalId in changed:
                continue
            host = self.by_guid(pipe)
            if host is None or pipe in changed:
                here = self._put_on_pipe(e, ON, host)
                if here is None:                                    # (its pipe is not there any more)
                    self._forget_piece(e.GlobalId)
                    self.remove([e.GlobalId])
                elif here:
                    out.append(e.GlobalId)
        return out

    def _forget_piece(self, guid):
        """A piece the program put went away with its pipe: not deleted by the architect — it is put again when the networks are gone by."""
        for b in self.file.by_type("IfcBuilding")[:1]:
            try:
                was = json.loads(self._params(b).get(STAMP) or "")
                if was["made"].pop(guid, None) is not None:
                    self._set_params(b, {STAMP: json.dumps(dict(was, away=1), sort_keys=True)})
            except (ValueError, KeyError, TypeError, AttributeError):
                pass

    # ------------------------------------------------------------ the pieces that stand on a pipe

    def pipe_pieces(self):
        """The pieces of the program that stand on a pipe."""
        f = self.file
        found = [e for cls in ("IfcValve", "IfcFlowMeter", "IfcStackTerminal") for e in f.by_type(cls)]
        found += [e for e in f.by_type("IfcPipeFitting") if e.ObjectType == "CLEANOUT"]
        return [e for e in found if self.kind_of(e.GlobalId) == KIND]

    def piece_room(self, pipe, kind):
        """(from, to) metres from the start of a pipe where the middle of a piece of this kind may be: clear of its ends and of the sockets
        there. None: the pipe is too short."""
        a, b, _z = self.segment_params(pipe)
        e, length = self.by_guid(pipe), float(np.linalg.norm(b - a))
        d, key = max(self._size(e)), self.system_of(pipe)
        how = pc.joint("pipe", *self._material_of(e), SYSTEMS[key][4] if key is not None else None)
        clear = pc.half(kind, d) + pc.reach(how, d) + 0.005
        return (clear, length - clear) if length > 2 * clear else None

    def _pipe_line(self, guid):
        """(its start, its way, its length) of a pipe."""
        a, b, _z = self.segment_params(guid)
        length = float(np.linalg.norm(b - a))
        return a, (b - a) / length, length

    def _pipes_by(self, point, reach, system=None):
        """[(m from its axis, the pipe)] of the pipes that pass this near a point, the nearest first."""
        out, p = [], np.asarray(point, float)
        for s in self.file.by_type("IfcPipeSegment"):
            g = s.GlobalId
            if self.kind_of(g) != "pipe" or system is not None and self.system_of(g) != system:
                continue
            a, way, length = self._pipe_line(g)
            off = float(np.linalg.norm(a + way * min(max(float(np.dot(p - a, way)), 0.0), length) - p))
            if off <= reach:
                out.append((round(off, 4), g))
        return sorted(out)

    def _put_on_pipe(self, e, reach, host=None):
        """A piece put on the pipe it is on, or on the one this near: whether anything of it changed; None: there is no pipe there. host: the
        pipe it was on."""
        p = self._params(e)
        kind, frame = p.get(PIECE), self._placement_si(e)
        here, system = frame[:3, 3].copy(), self.system_of(e.GlobalId)
        g = host.GlobalId if host is not None and self.kind_of(host.GlobalId) == "pipe" else None
        if g is not None:
            a, way, length = self._pipe_line(g)
            along = float(np.dot(here - a, way))
            if float(np.linalg.norm(a + way * min(max(along, 0.0), length) - here)) > ON:
                near = self._pipes_by(here, reach, system)
                if near:
                    g = near[0][1]                                  # (cut in two, made again: another is there)
                elif reach > ON:
                    return None
                else:                                               # (it went elsewhere: it goes with it, as far along it as it was)
                    here = a + way * min(max(float(p.get(ALONG) or 0.0), 0.0), length)
        else:
            near = self._pipes_by(here, reach, system)
            if not near:
                return None
            g = near[0][1]
        a, way, length = self._pipe_line(g)
        on = min(max(float(np.dot(here - a, way)), 0.0), length)
        if kind == pc.COWL:                                         # (at the pipe's end that is open)
            on = length if on > length / 2 else 0.0
            z = way if on else -way
        else:
            room = self.piece_room(g, kind)
            on = min(max(on, room[0]), room[1]) if room else length / 2
            z = -way if p.get(AGAINST) == "-1" else way
        y = frame[:3, 1] - z * float(np.dot(frame[:3, 1], z))
        y = y / np.linalg.norm(y) if np.linalg.norm(y) > 0.2 else self.handle_way(z)
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross(y, z), y, z, a + way * on
        d = max(self._size(self.by_guid(g)))
        size = "{:.1f}".format(1000 * d)
        if np.allclose(m, frame, atol=1e-6) and p.get(PIPE) == g and p.get(SIZE) == size:
            return False
        self._place(e, m)
        if p.get(SIZE) != size:
            self._piece_body(e, kind, d, system == "hot")
        self._set_params(e, {PIPE: g, ALONG: round(float(on), 4), SIZE: size})
        if reach <= ON and p.get(STAMP):
            self._stamp_followed(e, p[STAMP], frame, m)
        return True

    def _stamp_followed(self, e, raw, was, now):
        """A piece the program put, and nobody moved, went along with its pipe: it is still as the program put it."""
        try:
            stamp = json.loads(raw)
            home = self.storey_of(e.GlobalId)
            at, level = stamp["at"], next((float(z) for g, _n, z in self.storeys() if g == home), 0.0)
            put = np.array((at[0], at[1], at[2] + level - stamp.get("z", level)), dtype=float)
        except (ValueError, KeyError, TypeError, IndexError):
            return
        if np.linalg.norm(was[:3, 3] - put) <= 0.005:
            turn = math.degrees(math.atan2(now[1, 1], now[0, 1])) if math.hypot(now[0, 1], now[1, 1]) > 0.1 else 0.0
            stamp.update(at=[round(float(v), 4) + 0.0 for v in now[:3, 3]], a=round(turn, 3) + 0.0, z=round(level, 4))
            self._set_params(e, {STAMP: json.dumps(stamp, sort_keys=True)})

    @staticmethod
    def handle_way(way):
        """Which way a piece's handle looks on a pipe that goes this way, when nobody says: up — an upright pipe's: along −Y of the plan."""
        way = np.asarray(way, float)
        up = np.array((0.0, 0.0, 1.0)) if abs(way[2]) < 0.9 else np.array((0.0, -1.0, 0.0))
        up = up - way * float(np.dot(up, way))
        return up / np.linalg.norm(up)

    def _piece_body(self, element, kind, d, hot=False, lang=None):
        """A piece's body for a pipe of this diameter: its parts, each in its material's colour."""
        f, u = self.file, 1.0 / self.unit_scale
        if lang is None:
            from ..i18n import lang as language
            lang = language()
        self._clear_representations(element)
        items, looks = [], []
        for s in pc.tap(d, reuse.TAP_HIGH) if kind == pc.TAP else pc.solids(kind, d, hot):         # (0.743: a garden tap stands on no pipe)
            side, way = np.asarray(s.side, float), np.asarray(s.way, float)
            if s.form == "turn":
                items.append(self._turned_solid(s.outline, s.at, way, side))
            else:
                curve = f.createIfcPolyline([f.createIfcCartesianPoint((float(a * u), float(b * u))) for a, b in [*s.outline, s.outline[0]]])
                place = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(_floats(np.asarray(s.at, float) * u)), f.createIfcDirection(_floats(way)),
                                                    f.createIfcDirection(_floats(side)))
                items.append(f.createIfcExtrudedAreaSolid(f.createIfcArbitraryClosedProfileDef("AREA", None, curve), place,
                                                          f.createIfcDirection((0.0, 0.0, 1.0)), float(s.long * u)))
            looks.append(pc.LOOKS[s.look])
        api.geometry.assign_representation(f, product=element, representation=f.createIfcShapeRepresentation(
            self.body, self.body.ContextIdentifier, "SweptSolid", items))
        used = list(dict.fromkeys(looks))
        materials = {key: self._material(key, lang) for key in used}
        for item, key in zip(items, looks):
            f.createIfcStyledItem(item, [self._material_style(materials[key])], None)
        self._loose_material(element, [materials[k] for k in used], lang)

    def add_pipe_piece(self, kind, pipe, on, name, lang="pt", against=False, handle=None):
        """A piece `on` metres from the start of `pipe`, its handle looking along `handle` (3,; None: up). against: the water goes from the
        pipe's end to its start. Returns it, in the storey it is at and the pipe's system."""
        f, segment = self.file, self.by_guid(pipe)
        cls, predefined, own = CLASSES[kind]
        e = api.root.create_entity(f, ifc_class=cls, name=name, predefined_type=predefined)
        if own is not None:
            e.ObjectType = own
        a, b, _z = self.segment_params(pipe)
        way = (b - a) / np.linalg.norm(b - a)
        z = -way if against else way
        if kind == pc.COWL and on <= 1e-6:
            z = -way
        y = np.asarray(handle, float) if handle is not None else self.handle_way(z)
        y = y - z * float(np.dot(y, z))
        y = y / np.linalg.norm(y) if np.linalg.norm(y) > 1e-6 else self.handle_way(z)
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross(y, z), y, z, a + way * float(on)
        self._place(e, m)
        d, system = max(self._size(segment)), self.system_of(pipe)
        self._piece_body(e, kind, d, system == "hot", lang)
        api.spatial.assign_container(f, products=[e], relating_structure=self.storey_at(float(m[2, 3])))
        self._mark(e, KIND)
        self._set_params(e, {PIECE: kind, PIPE: pipe, ALONG: round(float(on), 4), SIZE: "{:.1f}".format(1000 * d), AGAINST: "-1" if against else ""})
        if system is not None:
            self.set_system([e.GlobalId], system, lang)
        return e

    def piece_params(self, guid):
        """{kind, pipe (None: it stands on none), at (3,), way (3,), handle (3,), size (mm)} of a piece that stands on a pipe, or None."""
        e = self.by_guid(guid)
        if e is None or self.kind_of(guid) != KIND:
            return None
        p, m = self._params(e), self._placement_si(e)
        pipe = p.get(PIPE)
        return {"kind": p.get(PIECE), "pipe": pipe if pipe and self.by_guid(pipe) is not None else None, "at": m[:3, 3].copy(), "way": m[:3, 2].copy(),
                "handle": m[:3, 1].copy(), "size": float(p.get(SIZE) or 0.0), "against": p.get(AGAINST) == "-1"}
