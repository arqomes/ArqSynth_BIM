"""(0.746) The technical zones (core/mep/zones.py) in the IFC, mixed into IfcModel: IfcSpatialZone, aggregated to the storey it was drawn on — its name,
its body the outline extruded between its two heights; what it is for and its rule in ArqSynth_Parametros («ZonaTecnica», JSON).

As the rooms, a zone is a space and no element: it is never among the document's objects, so no render, table, section or clash finds it.
IFC2X3 has no such class: none can be kept in a file of that schema (EditRefused "zones_schema")."""

import json

import numpy as np

import ifcopenshell
import ifcopenshell.api

from ..core.mep import zones as zn
from .edit import EditRefused

api = ifcopenshell.api
CLASS, DATA, TYPE = "IfcSpatialZone", "ZonaTecnica", "ZONA_TECNICA"
KEYS = ("kind", "rule", "groups", "span", "own", "source")


class TechZoneMixin:
    def _tech_zones(self):
        if self.file.schema == "IFC2X3":
            return []
        return [z for z in self.file.by_type(CLASS) if self._params(z).get(DATA)]

    def tech_zones(self):
        """[{guid, name, storey, outline [(x, y)], kind, rule, groups, span, own, source}], in the order they were made."""
        out = []
        for zone in self._tech_zones():
            try:
                data = json.loads(self._params(zone)[DATA])
            except (TypeError, ValueError):
                continue
            outline = self._zone_outline(zone)
            if isinstance(data, dict) and outline is not None and data.get("kind") in zn.KINDS and data.get("rule") in zn.RULES:
                out.append({"guid": zone.GlobalId, "name": zone.Name or "", "storey": self.space_storey(zone.GlobalId), "outline": outline,
                            "kind": data["kind"], "rule": data["rule"], "groups": [g for g in data.get("groups") or () if g in zn.GROUPS],
                            "span": data.get("span") if data.get("span") in zn.SPANS else "storey",
                            "own": tuple(float(v) for v in (data.get("own") or (0.0, 0.0))[:2]), "source": data.get("source") or "drawn"})
        return out

    def _zone_outline(self, zone):
        solid = next((i for r in (zone.Representation.Representations if zone.Representation else ()) for i in r.Items
                      if i.is_a("IfcExtrudedAreaSolid")), None)
        if solid is None:
            return None
        curve, s, m = solid.SweptArea.OuterCurve, self.unit_scale, self.placement(zone.GlobalId)
        points = curve.Points.CoordList if curve.is_a("IfcIndexedPolyCurve") else [p.Coordinates for p in curve.Points]
        return [tuple(float(v) for v in (m @ np.array((x * s, y * s, 0.0, 1.0)))[:2]) for x, y in points[:-1]]

    def add_tech_zone(self, storey, outline, name, data):
        """A zone on a storey. data: KEYS. Returns its GlobalId."""
        if self.file.schema == "IFC2X3":
            raise EditRefused("zones_schema")
        zone = api.root.create_entity(self.file, ifc_class=CLASS, name=name, predefined_type="USERDEFINED")
        zone.ObjectType = TYPE
        api.aggregate.assign_object(self.file, products=[zone], relating_object=self.storey(storey))
        self._set_params(zone, {DATA: json.dumps({k: data[k] for k in KEYS}, sort_keys=True)})
        self._shape_tech_zone(zone, storey, outline, data)
        return zone.GlobalId

    def set_tech_zone(self, guid, storey=None, outline=None, name=None, data=None):
        """What is said of a zone changed; the rest as it was."""
        zone, before = self.by_guid(guid), next((z for z in self.tech_zones() if z["guid"] == guid), None)
        if zone is None or before is None:
            return
        if name is not None:
            zone.Name = name
        if storey is not None and storey != before["storey"]:
            api.aggregate.assign_object(self.file, products=[zone], relating_object=self.storey(storey))
        data = dict({k: before[k] for k in KEYS}, **(data or {}))
        self._set_params(zone, {DATA: json.dumps({k: data[k] for k in KEYS}, sort_keys=True)})
        self._shape_tech_zone(zone, storey or before["storey"], outline or before["outline"], data)

    def remove_tech_zones(self, guids):
        for guid in guids:
            zone = self.by_guid(guid)
            if zone is not None and zone.is_a(CLASS):
                api.root.remove_product(self.file, product=zone)

    def refresh_tech_zones(self, gone=None):
        """The zones' bodies made again: a storey is new, moved or — `gone` — about to go. With it go its own zones, but those of every storey: they
        are the lowest other one's then."""
        zones = self.tech_zones() if self._tech_zones() else []
        others = [guid for guid, _n, _z in sorted(self.storeys(), key=lambda s: s[2]) if guid != gone]
        for z in zones:
            storey = z["storey"]
            if storey == gone or storey is None:
                if z["span"] != "all" or not others:
                    self.remove_tech_zones([z["guid"]])
                    continue
                storey = others[0]
                api.aggregate.assign_object(self.file, products=[self.by_guid(z["guid"])], relating_object=self.storey(storey))
            self._shape_tech_zone(self.by_guid(z["guid"]), storey, z["outline"], z, gone)

    def _shape_tech_zone(self, zone, storey, outline, data, gone=None):
        f, u = self.file, 1.0 / self.unit_scale
        levels = [(guid, float(z)) for guid, _n, z in self.storeys() if guid != gone]
        heights = {guid: min((b - z for _g, b in levels if b > z + 1e-6), default=self._space_height(guid)) for guid, z in levels}
        level = dict(levels)[storey]
        low, high = zn.band(data["span"], level, heights[storey], min(z for _g, z in levels), max(z + heights[g] for g, z in levels), data["own"])
        m = np.eye(4)
        m[2, 3] = low
        self._place(zone, m)
        self._clear_representations(zone)
        ring = [(float(x) * u, float(y) * u) for x, y in outline]
        curve = f.createIfcIndexedPolyCurve(f.createIfcCartesianPointList2D(ring + ring[:1]), None, False)
        solid = f.createIfcExtrudedAreaSolid(
            f.createIfcArbitraryClosedProfileDef("AREA", None, curve),
            f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), f.createIfcDirection((0.0, 0.0, 1.0)),
                                        f.createIfcDirection((1.0, 0.0, 0.0))),
            f.createIfcDirection((0.0, 0.0, 1.0)), float((high - low) * u))
        body = f.createIfcShapeRepresentation(self.body, self.body.ContextIdentifier, "SweptSolid", [solid])
        api.geometry.assign_representation(f, product=zone, representation=body)
