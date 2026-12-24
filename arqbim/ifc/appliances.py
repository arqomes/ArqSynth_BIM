"""Appliances (0.171, Phase 10, step 1), mixed into IfcModel: a kitchen's or a laundry's — an IfcElectricAppliance
(ELECTRICCOOKER: a hob, an oven; DISHWASHER, WASHINGMACHINE, FRIDGE_FREEZER, MICROWAVE; USERDEFINED COOKERHOOD) or
an IfcBurner (USERDEFINED GASHOB: a gas hob) — put as a fixture is (its back's middle, its angle), its body from
core/appliances.boxes, its connections as IfcDistributionPorts (cold water, waste water, gas) so that pipes start
from them. A hob set in a worktop cuts it (the worktop's body is made again with the hole, core/appliances).

ArqSynth_Parametros: Elemento "appliance", Aparelho (its key), Angulo."""

import math

import numpy as np

import ifcopenshell.api as api
import ifcopenshell.api.system  # noqa: F401
import ifcopenshell.util.element as ue

from ..core import appliances as core_app
from ..core.mep import pieces as pc
from ..core.mep import reuse, sewer
from .sanitary import angle_of


def appliance_frame(back, angle):
    a = math.radians(float(angle))
    x = np.array((math.cos(a), math.sin(a), 0.0))
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, np.cross((0.0, 0.0, 1.0), x), (0.0, 0.0, 1.0), back
    return m


NOT_DRINKABLE = ("Água não potável", "Non-potable water")             # (0.743: ifc/systems.SYSTEMS["reuse"] says the same)
RAIN_TANK_KEPT = {"under": "NivelAgua", "air": "Folga", "turned": "Atravessado", "inlet": "Entrada", "inlet_z": "EntradaNivel", "outlet": "Saida"}


class ApplianceMixin:
    def add_appliance(self, back, angle, kind, name, lang="pt", storey=None, data=None):
        """An appliance of this kind (core/appliances.APPLIANCES), the middle of its back at `back` (3,: at its
        floor), its width along `angle` degrees; data (0.730): what is kept of a tank or a pump. Returns it."""
        f = self.file
        ifc_class, predefined, object_type, _size, _z0, _cut, _ports = core_app.APPLIANCES[kind]
        element = api.root.create_entity(f, ifc_class=ifc_class, name=name, predefined_type=predefined)
        if object_type:
            element.ObjectType = object_type
        m = appliance_frame(np.asarray(back, dtype=float), angle)
        self._place(element, m)
        tap = kind == core_app.GARDEN_TAP                # (0.743) made of its own parts, each of its material
        if tap:
            self._piece_body(element, pc.TAP, reuse.TAP_SIZE, lang=lang)
        else:
            self._appliance_body(element, kind, data)
        container = self.storey(storey) if storey is not None else self.storey_at(float(back[2]))
        api.spatial.assign_container(f, products=[element], relating_structure=container)
        made_of = "betao_armado" if kind == core_app.TANK and (data or {}).get("place") == "buried" or \
            kind in core_app.CHAMBERS + (core_app.RAIN_TANK,) else "aco"
        if not tap:
            api.material.assign_material(f, products=[element], type="IfcMaterial", material=self._material(made_of, lang))
        if kind in core_app.REUSE:
            element.Description = NOT_DRINKABLE[0 if lang == "pt" else 1]
        self._mark(element, "appliance")
        self._set_params(element, {"Aparelho": kind, "Angulo": float(angle)})
        heater = kind in core_app.HEATERS                # (0.638) a water heater: its capacity, the hot water OUT of it
        if heater:
            self._set_params(element, {"Capacidade": float(core_app.HEATERS[kind][2])})
        if kind in core_app.OWN_DATA:
            self._keep_supply(element, kind, data)
        for port_name, at, system, *way in core_app.ports(kind, data):
            port = api.system.add_port(f, element=element)
            port.Name, port.PredefinedType, port.SystemType = port_name, "PIPE", system
            port.FlowDirection = "SOURCE" if port_name in ("drain", "outlet") or (heater and port_name == "hot") else "SINK"
            self._place_appliance_port(port, m, kind, data, at, *way)
        if ifc_class in ("IfcElectricAppliance", "IfcPump"):     # (0.198) its supply: a conduit and its circuit come to it
            port = api.system.add_port(f, element=element)
            port.Name, port.PredefinedType, port.SystemType, port.FlowDirection = "power", "CABLE", "ELECTRICAL", "SINK"
            p = m[:3, 3] + m[:3, :3] @ np.array((0.0, 0.0, _z0 + core_app.POWER_PORT_UP))
            self._place(port, self._port_frame(p, m[:3, :3] @ np.array((0.0, -1.0, 0.0)), None))
        return element

    def _place_appliance_port(self, port, m, kind, data, at, way=(0.0, -1.0, 0.0)):
        """A connection put where it is on its appliance's back, pointing out of it. (0.743) way: where it points to, in its frame."""
        p = m[:3, 3] + m[:3, :3] @ (np.asarray(at, dtype=float) - np.array((core_app.size(kind, data)[0] / 2, 0.0, 0.0)))
        self._place(port, self._port_frame(p, m[:3, :3] @ np.array((*way, 0.0)[:3], dtype=float), None))

    def _appliance_body(self, element, kind, data=None):
        f, u, w = self.file, 1.0 / self.unit_scale, core_app.size(kind, data)[0]
        items = []
        for box in core_app.boxes(kind, data):
            x0, y0, z0, x1, y1, z1 = box[:6]
            x0, x1 = x0 - w / 2, x1 - w / 2                      # (its frame at its back's middle)
            centre = f.createIfcAxis2Placement2D(
                f.createIfcCartesianPoint((float((x0 + x1) / 2 * u), float((y0 + y1) / 2 * u))), None)
            if len(box) > 6 and box[6] != "round":              # (0.730) hollow: a water tank's walls
                def ring(a, b, c, d):
                    return self._ring_curve([(a - w / 2, b), (c - w / 2, b), (c - w / 2, d), (a - w / 2, d)])
                profile = f.createIfcArbitraryProfileDefWithVoids("AREA", None, ring(box[0], y0, box[3], y1), [ring(*hole) for hole in box[6]])
            elif len(box) > 6:                                   # (0.638) "round": a tank, a flue
                profile = f.createIfcCircleProfileDef("AREA", None, centre, float(min(x1 - x0, y1 - y0) / 2 * u))
            else:
                profile = f.createIfcRectangleProfileDef("AREA", None, centre, float((x1 - x0) * u),
                                                         float((y1 - y0) * u))
            items.append(f.createIfcExtrudedAreaSolid(
                profile, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, float(z0 * u))), None, None),
                f.createIfcDirection((0.0, 0.0, 1.0)), float((z1 - z0) * u)))
        api.geometry.assign_representation(f, product=element, representation=f.createIfcShapeRepresentation(
            self.body, self.body.ContextIdentifier, "SweptSolid", items))

    # ------------------------------------------------------------ (0.730) tanks and pumps, (0.731) chambers

    def _keep_supply(self, element, kind, data):
        """What is kept of a tank, a pump or a chamber, and what of it other programs look for."""
        if kind in core_app.CHAMBERS:
            data = dict(core_app.CHAMBER_FIRST, **(data or {}))
            side, deep = float(data["side"]), float(data["deep"])
            self._set_params(element, {"Lado": side, "Profundidade": deep, "TampaVedada": "1" if data["sealed"] else ""})

            def length(m):
                return self.file.createIfcPositiveLengthMeasure(round(m / self.unit_scale, 6))
            self._edit_pset(element, "Pset_DistributionChamberElementTypeInspectionChamber", {
                "ChamberLengthOrRadius": length(side), "ChamberWidth": length(side), "WallThickness": length(sewer.wall_of(deep)),
                "BaseThickness": length(sewer.BASE)})
        elif kind == core_app.RAIN_TANK:                # (0.743)
            data = dict(reuse.FIRST, **(data or {}))
            shape = reuse.shape(data)
            self._set_params(element, {"Litros": float(data["litres"]), "Compartimentos": int(shape.cells), **{
                name: (str(data[key]) if key == "outlet" else ("1" if data[key] else "") if key == "turned" else float(data[key]))
                for key, name in RAIN_TANK_KEPT.items()}})
            self._edit_pset(element, "Pset_TankTypeCommon", {
                "NominalCapacity": self.file.createIfcVolumeMeasure(round(shape.whole / 1000.0, 3)),
                "EffectiveCapacity": self.file.createIfcVolumeMeasure(round(shape.litres / 1000.0, 3))})
        elif kind == core_app.TANK:
            data = dict(core_app.TANK_FIRST, **(data or {}))
            shape = core_app.tank_shape(data)
            self._set_params(element, {"Litros": float(data["litres"]), "Lugar": shape.place, "Compartimentos": int(shape.cells)})
            self._edit_pset(element, "Pset_TankTypeCommon", {
                "NominalCapacity": self.file.createIfcVolumeMeasure(round(shape.full / 1000.0, 3)),
                "EffectiveCapacity": self.file.createIfcVolumeMeasure(round(shape.litres / 1000.0, 3))})
        else:
            data = dict(core_app.PUMP_FIRST, **(data or {}))
            self._set_params(element, {"Bombas": int(data["units"]), "Fabricante": data["maker"], "Referencia": data["model"],
                                       "Curva": data["curve"], "Potencia": float(data["power"])})
            if data["maker"] or data["model"] or "Pset_ManufacturerTypeInformation" in ue.get_psets(element):
                self._edit_pset(element, "Pset_ManufacturerTypeInformation", {"Manufacturer": data["maker"] or None,
                                                                              "ModelReference": data["model"] or None})

    def _edit_pset(self, element, name, values):
        there = ue.get_psets(element).get(name)
        pset = self.file.by_id(there["id"]) if there else api.pset.add_pset(self.file, product=element, name=name)
        api.pset.edit_pset(self.file, pset=pset, properties=values)

    def is_supply(self, guid):
        """(0.730) Whether it is a water tank or a pump of the program's."""
        element = self.by_guid(guid)
        return element is not None and element.is_a() in ("IfcTank", "IfcPump") and \
            self._params(element).get("Aparelho") in core_app.SUPPLY

    def supply_data(self, guid):
        """What is kept of a tank ({litres, place, cells}), a pump ({units, maker, model, curve, power}) or (0.731) a chamber
        ({side, deep, sealed})."""
        p = self._params(self.by_guid(guid))
        if p.get("Aparelho") in core_app.CHAMBERS:
            first = core_app.CHAMBER_FIRST
            return {"side": float(p.get("Lado") or first["side"]), "deep": float(p.get("Profundidade") or first["deep"]),
                    "sealed": bool(p.get("TampaVedada"))}
        if p.get("Aparelho") == core_app.RAIN_TANK:      # (0.743)
            out = {"litres": float(p.get("Litros") or reuse.FIRST["litres"]), "cells": int(p.get("Compartimentos") or 1)}
            for key, name in RAIN_TANK_KEPT.items():
                out[key] = bool(p.get(name)) if key == "turned" else p.get(name) or reuse.FIRST[key] if key == "outlet" else \
                    float(reuse.FIRST[key] if p.get(name) in (None, "") else p[name])
            return out
        if p.get("Aparelho") == core_app.TANK:
            return {"litres": float(p.get("Litros") or core_app.TANK_FIRST["litres"]), "place": p.get("Lugar") or "inside",
                    "cells": int(p.get("Compartimentos") or 1)}
        return {"units": int(p.get("Bombas") or 1), "maker": p.get("Fabricante") or "", "model": p.get("Referencia") or "",
                "curve": p.get("Curva") or "", "power": float(p.get("Potencia") or 0.0)}

    def set_supply(self, guid, values, back=None, angle=None):
        """A tank, a pump or a chamber given other data — its body and its connections are made again to its measures — and, when they
        are given, another place (back) and angle. What is joined to it stays joined: the pipes are not moved."""
        element, p = self.by_guid(guid), self.appliance_params(guid)
        data = dict(p["supply"], **values)
        back, angle = p["back"] if back is None else back, p["angle"] if angle is None else float(angle)
        m = appliance_frame(np.asarray(back, dtype=float), angle)
        self._place(element, m)
        self._clear_representations(element)
        self._appliance_body(element, p["kind"], data)
        self._set_params(element, {"Angulo": angle})
        self._keep_supply(element, p["kind"], data)
        ports = {port.Name: port for port in self.ports(guid)}
        for name, at, _system, *way in core_app.ports(p["kind"], data):
            if name in ports:
                self._place_appliance_port(ports[name], m, p["kind"], data, at, *way)
        if "power" in ports:
            at = m[:3, 3] + m[:3, :3] @ np.array((0.0, 0.0, core_app.POWER_PORT_UP))
            self._place(ports["power"], self._port_frame(at, m[:3, :3] @ np.array((0.0, -1.0, 0.0)), None))

    def appliance_params(self, guid):
        """{kind, the middle of its back (3,), its angle} of an appliance made by this program."""
        e = self.by_guid(guid)
        p = self._params(e)
        m = self._placement_si(e)
        out = {"kind": p.get("Aparelho") or "hob", "back": m[:3, 3].copy(), "angle": angle_of(float(p.get("Angulo") or 0.0), m)}
        if out["kind"] in core_app.HEATERS:              # (0.638) litres (a tank) or litres a minute (as it runs)
            out["capacity"] = float(p.get("Capacidade") or core_app.HEATERS[out["kind"]][2])
        if out["kind"] in core_app.OWN_DATA:             # (0.730) a tank's or a pump's own data; (0.731) a chamber's
            out["supply"] = self.supply_data(guid)
        return out

    def set_heater_capacity(self, guid, capacity):
        """(0.638) A water heater's capacity (litres, or litres a minute for one that heats as the water runs)."""
        self._set_params(self.by_guid(guid), {"Capacidade": float(capacity)})

    def worktop_cutouts(self):
        """[plan rings (4 corners)] of what is set in a worktop: hobs (0.171) and kitchen sinks."""
        out = []
        for cls in ("IfcElectricAppliance", "IfcBurner"):
            for e in self.file.by_type(cls):
                p = self._params(e)
                if p.get("Elemento") == "appliance" and p.get("Aparelho") in core_app.SET_IN_WORKTOP:
                    a = self.appliance_params(e.GlobalId)
                    out.append(core_app.cutout_ring(a["kind"], a["back"][:2], a["angle"]))
        for e in self.file.by_type("IfcSanitaryTerminal"):
            p = self._params(e)
            if p.get("Louca") == "kitchen_sink":
                fp = self.fixture_params(e.GlobalId)
                out.append(core_app.sink_ring(fp["back"][:2], fp["angle"]))
        return [r for r in out if r is not None]
