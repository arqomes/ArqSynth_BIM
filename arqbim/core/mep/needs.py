"""(0.722) What the building asks of its installations (docs/ARQSYNTH_AUTOMEP.md §5), read from the equipment that is in
it: each room's connections — water, drains, gas, air —, joined or not; its electric appliances and points; and what is
missing before the networks can be thought out. A room with no equipment asks for no network: what is usual in a type of
building is not a need."""

from dataclasses import dataclass, field

WATER = ("cold", "hot")
DRAINS = ("sewage", "waste", "rain")
SANITARY = ("wc", "basin", "hand_basin", "bidet", "shower", "bath")
OUTSIDE = ("exterior", "recreio")           # (model/program_rules.USES: rooms with no light or air to ask for)


@dataclass
class Equipment:
    id: str
    name: str
    kind: str = ""                          # the program's own kind ("wc", "washing_machine"…), or ""
    group: str = "equipment"                # "sanitary" | "appliance" | "heater" | "equipment" | "outlet" | "light" |
    #                                         "supply" (0.730: a tank, a pump)
    room: str = None                        # a room's id
    storey: str = None
    ports: list = field(default_factory=list)       # [(system, joined)] — the electrical ones apart
    power: float = 0.0                      # W, when known
    electric: bool = False                  # it is fed by a circuit
    circuit: bool = False                   # …and is in one


@dataclass
class Room:
    id: str
    name: str
    use: str = "outro"                      # model/program_rules.USES' key
    storey: str = None
    area: float = 0.0
    external: bool = False
    windows: int = 0                        # openings to the outside


@dataclass
class Row:
    """A room (or what is in none) and what its equipment asks."""
    room: Room
    systems: dict = field(default_factory=dict)     # system -> [connections, joined]
    appliances: int = 0                     # fed by a circuit
    fed: int = 0                            # …in one
    power: float = 0.0                      # W of the ones whose power is known
    outlets: int = 0
    lights: int = 0
    equipment: list = field(default_factory=list)

    @property
    def asks(self):
        return bool(self.systems or self.appliances or self.outlets or self.lights)


@dataclass
class Missing:
    code: str
    room: str = None
    elements: tuple = ()


def rows(rooms, equipment):
    """[Row]: every room in the order given, then one for the equipment in no room (its `room` None)."""
    out = {r.id: Row(r) for r in rooms}
    loose = Row(None)
    for e in equipment:
        row = out.get(e.room, loose)
        row.equipment.append(e.id)
        for system, joined in e.ports:
            if system:
                count = row.systems.setdefault(system, [0, 0])
                count[0] += 1
                count[1] += bool(joined)
        if e.group == "outlet":
            row.outlets += 1
        elif e.group == "light":
            row.lights += 1
        elif e.electric:
            row.appliances += 1
            row.fed += bool(e.circuit)
            row.power += e.power
    return list(out.values()) + ([loose] if loose.equipment else [])


def totals(found):
    """{system: [connections, joined]} of every row, and the appliances' ("power")."""
    out = {}
    for row in found:
        for system, (n, joined) in row.systems.items():
            count = out.setdefault(system, [0, 0])
            count[0] += n
            count[1] += joined
        if row.appliances:
            count = out.setdefault("power", [0, 0])
            count[0] += row.appliances
            count[1] += row.fed
    return out


def asked(found):
    """What the equipment calls for: "water", "sewer", "power" (context.missing)."""
    out = []
    if any(s in row.systems for row in found for s in WATER):
        out.append("water")
    if any(s in row.systems for row in found for s in ("sewage", "waste")):
        out.append("sewer")
    if any(row.appliances or row.outlets or row.lights for row in found):
        out.append("power")
    return tuple(out)


def missing(rooms, equipment, found=None):
    """[Missing]: what is not there yet and the installations wait for — by room, then for the whole building."""
    found = found if found is not None else rows(rooms, equipment)
    by_room = {}
    for e in equipment:
        by_room.setdefault(e.room, []).append(e)
    out = []
    for row in found:
        room = row.room
        if room is None:
            continue
        kinds = {e.kind for e in by_room.get(room.id, ())}
        groups = {e.group for e in by_room.get(room.id, ())}
        if room.use == "sanitario" and "sanitary" not in groups:
            out.append(Missing("wc_empty", room.id))
        elif room.use == "cozinha" and "kitchen_sink" not in kinds:
            out.append(Missing("kitchen_no_sink", room.id))
        elif room.use == "lavandaria" and not row.systems:
            out.append(Missing("laundry_empty", room.id))
        inside = not room.external and room.use not in OUTSIDE
        if inside and room.use in ("sanitario", "cozinha") and not room.windows:
            out.append(Missing("no_window", room.id))
        if inside and not row.lights:
            out.append(Missing("no_light", room.id))
    silent = tuple(e.id for e in equipment if e.group in ("sanitary", "heater") and not e.ports)
    if silent:
        out.append(Missing("no_ports", None, silent))
    if any("hot" in row.systems for row in found) and not any(e.group == "heater" for e in equipment):
        out.append(Missing("no_heater", None, tuple(e.id for e in equipment if any(s == "hot" for s, _j in e.ports))))
    outside = tuple(e.id for e in equipment if e.room is None and e.group in ("sanitary", "appliance"))    # (a unit
    #                                                                       outside, a heater on a terrace: as it should)
    if outside and rooms:
        out.append(Missing("in_no_room", None, outside))
    return out
