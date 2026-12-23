"""(0.733) The telecommunications' star in the IFC: each point says which cabinet it goes to, and is in that cabinet's
IfcDistributionSystem (DATA); the building's cabinet is told on the others'. Their ducts, when they are drawn, go one by one
from the cabinet to the point (IfcCableCarrierSegment), as the circuits' conduits (ifc/conduits.py) but not in turn."""

import numpy as np

import ifcopenshell.api as api
import ifcopenshell.api.system  # noqa: F401

from .conduits import MIN_RUN

IN_WALL = 0.08                      # m: how deep in its wall a door station's duct goes up
CABINET = "Armario"                 # a point's, a cabinet's: the GlobalId of the cabinet it goes to
SYSTEM = {"pt": "Telecomunicações", "en": "Telecommunications"}


class TelecomMixin:
    def telecom_of(self, guid):
        """The cabinet a point goes to, or None — it says none, or that one is no longer there."""
        e = self.by_guid(guid)
        home = self._params(e).get(CABINET) if e is not None else None
        return home if home and self.by_guid(home) is not None else None

    def _telecom_systems(self):
        """{cabinet: its IfcDistributionSystem}."""
        return {self._params(s).get(CABINET): s for s in self.file.by_type("IfcDistributionSystem", include_subtypes=False)
                if s.PredefinedType == "DATA" and self._params(s).get(CABINET)}

    def set_telecom(self, links, lang="pt"):
        """{point: its cabinet} as they are to be: each told on the point and in the cabinet's system, those of no cabinet out
        of any, a system whose cabinet went gone."""
        systems = self._telecom_systems()
        for home, system in list(systems.items()):
            if self.by_guid(home) is None or home not in links.values():
                api.system.remove_system(self.file, system=system)
                del systems[home]
        for home in dict.fromkeys(links.values()):
            if home not in systems:
                system = systems[home] = api.system.add_system(self.file, ifc_class="IfcDistributionSystem")
                system.PredefinedType = "DATA"
                self._set_params(system, {CABINET: home})
            system, cabinet = systems[home], self.by_guid(home)
            system.Name = "{} — {}".format(SYSTEM.get(lang, SYSTEM["pt"]), cabinet.Name or "")
            inside = {o.GlobalId: o for rel in getattr(system, "IsGroupedBy", None) or () for o in rel.RelatedObjects}
            wanted = {g for g, h in links.items() if h == home} | {home}
            out = [o for g, o in inside.items() if g not in wanted]
            if out:
                api.system.unassign_system(self.file, products=out, system=system)
            new = [self.by_guid(g) for g in sorted(wanted) if g not in inside and self.by_guid(g) is not None]
            if new:
                api.system.assign_system(self.file, products=new, system=system)
        for g, home in links.items():
            e = self.by_guid(g)
            if e is not None and self._params(e).get(CABINET) != home:
                self._set_params(e, {CABINET: home})

    def route_link(self, cabinet, point, spec, z, across=0.0, shift=0.0, name="Tubo", lang="pt"):
        """The duct from a cabinet's top, `across` m from its middle along it, to a point — `shift` m from its middle, when it is a
        cabinet too —: up to the height z, across and down. Returns its pieces (their GlobalIds)."""
        m = self._placement_si(self.by_guid(cabinet))
        a = m[:3, 3] + m[:3, 0] * across + m[:3, 1] * 0.06 + np.array((0.0, 0.0, self._box_top(cabinet)))
        port, b = self._wire_point(point)
        if shift:
            port, b = None, b + self._placement_si(self.by_guid(point))[:3, 0] * shift
        stops = [a]
        if abs(float(a[2]) - z) >= MIN_RUN:
            stops.append(np.array((a[0], a[1], z)))
        d = b
        if self.point_params(point)["kind"] == "door_station":      # (inside its wall, never up the front of the building)
            d = b - self._placement_si(self.by_guid(point))[:3, 1] * IN_WALL
        if float(np.linalg.norm((d - a)[:2])) >= MIN_RUN and abs(float(b[2]) - z) >= MIN_RUN:
            stops.append(np.array((d[0], d[1], z)))
        if d is not b:
            stops.append(d)
        stops.append(b)
        pieces, made = [], []
        for p, q in zip(stops, stops[1:]):
            if float(np.linalg.norm(q - p)) < MIN_RUN:
                continue
            g = self.add_segment(spec, p[:2], q[:2], float(p[2]), "{} {}".format(name, self.count("IfcCableCarrierSegment") + 1), lang,
                                 storey=self.storey_of(point), end_z=float(q[2]),
                                 x_dir=self._across(pieces[-1]) if pieces else None).GlobalId
            if pieces:
                bend = self.join_segments(pieces[-1], g, lang)
                if bend:
                    made.append(bend)
            pieces.append(g)
        if pieces and port is not None and self.connected(port) is None:
            self.connect_to_port(pieces[-1], port)
        return pieces + made

    def _box_top(self, guid):
        """The height of the top of a point's box over its floor."""
        from .electrical import POINTS
        p = self.point_params(guid)
        return p["height"] + POINTS[p["kind"]][2][2] / 2.0
