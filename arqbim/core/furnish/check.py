"""(0.677) Whether the furniture of a room works (docs/ARQSYNTH_AUTOFURNISHING.md §3, §5) — the furniture that is
there, whoever placed it: bodies over each other, in a door's way, shutting a window; a piece with no room to be
used; a place nobody gets to with the width asked; no room to turn when the profile asks for it. The same test a
position goes through when the program arranges a room (scene.Scene.refuses, Scene.cut)."""

from dataclasses import dataclass, field

from . import flow as flows
from . import scene as scenes


@dataclass
class Issue:
    code: str                   # scene.REASONS
    key: str = ""               # the thing it is about (its identifier; "": the room)
    name: str = ""
    hard: bool = True           # False: it counts against the arrangement, it does not break it
    data: dict = field(default_factory=dict)


@dataclass
class Report:
    issues: list = field(default_factory=list)
    throat: float = None        # m: the widest a person can be and get from the doors to everything; None: no ways
    free_area: float = 0.0
    walk_area: float = 0.0
    things: int = 0

    def hard(self):
        return [i for i in self.issues if i.hard]


def check(scene):
    """The room of a Scene as it is: Report. Each thing standing in it (scene.fixed) is taken in the way of using
    it that works, when one does."""
    report = Report(things=len(scene.fixed))
    things = list(scene.fixed)
    # (0.680) first each thing in the way of using it that works, whatever the order they come in: a corner unit
    # read before the unit round the corner is not «used from its front» when that one is looked at
    for k, thing in enumerate(things):
        if thing.item is None:
            continue
        others = [t for j, t in enumerate(things) if j != k]
        ways = scene.ways_of(thing.item)
        if len(ways) > 1:
            things[k] = next((way for way in ways if scene.refuses(way, others) is None), things[k])
    for k, thing in enumerate(things):
        others = [t for j, t in enumerate(things) if j != k]
        ways = scene.ways_of(thing.item) if thing.item is not None else [thing]
        first = None
        for way in ways:
            why = scene.refuses(way, others)
            if why is None:
                things[k], first = way, None
                break
            # (of the ways that fail, the one that got furthest is said: «something stands in its use space» tells
            # more than «used from the wall's side it has no room»)
            if first is None or scenes.REASONS.index(why) > scenes.REASONS.index(first[0]):
                first = (why, way)
        if first is not None:
            things[k] = first[1]
            report.issues.append(Issue(first[0], thing.key, thing.bodies[0][3]))
        for code, label, share in things[k].soft:
            report.issues.append(Issue(code, thing.key, thing.bodies[0][3], hard=False,
                                       data={"what": label, "share": round(share, 2)}))
    free = scene.free(things)
    report.free_area = round(float(free.area), 2)
    flow = flows.Flow(free, scene.profile.passage)
    report.walk_area = round(flow.largest(), 2)
    if scene.approaches:
        home = flow.reaching(scene.approaches[0])
        for k, approach in enumerate(scene.approaches[1:], 1):
            if not home & flow.reaching(approach):
                report.issues.append(Issue(scenes.PATH, "", "", data={"door": k, "width": scene.profile.passage}))
        for thing in things:
            for place in thing.used_from():
                if not home & flow.reaching(place):
                    report.issues.append(Issue(scenes.PATH, thing.key, thing.bodies[0][3],
                                               data={"width": scene.profile.passage}))
                    break
        if scene.profile.turning and not any(
                flows.turning(free, scene.profile.turning, scene.profile.passage, a) for a in scene.approaches):
            report.issues.append(Issue(scenes.TURNING, "", "", data={"diameter": scene.profile.turning}))
    report.throat = scene.throat(things)
    return report
