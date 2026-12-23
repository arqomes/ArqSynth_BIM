"""(0.637) The waste water networks worked out (chapter F, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md): from the model
as it is connected — fixture → branch → tee → stack → collector —, each sewage / waste water network (the pipes and
fittings joined by their ports; a waste water branch may join a sewage stack: one network) with:

- its outlet: the lowest free end (the foot of the stack, the collector's end towards the street) — the water runs to
  it; the other free ends are ventilation;
- for each pipe: the fixtures that drain through it (those on its far side from the outlet), their accumulated
  discharge Qa, the design flow Qc (core/drainage.py: DR 23/95), and what it is:
  · "single" — one fixture's own branch (ramal de descarga individual): no thinner than that fixture asks; (0.731) when its trap is
    farther from the ventilated section than the regulation lets a full pipe be (core/mep/vents.reach), half full at the most;
  · "branch" — a branch of several fixtures, laid to a fall: half full at the most;
  · "stack" — upright, with several fixtures (tubo de queda): by its occupation rate, 50 mm at the least;
  · "collector" — laid to a fall, with a stack's water (coletor predial): half full, 100 mm at the least;
  · "link" — (0.731) the pipe from the last chamber to the public network (ramal de ligação: RamalLigacao): 125 mm at the least;
  · "vent" — no fixture drains through it (the stack above its last branch): not checked;
  none thinner than a pipe that drains into it; the ones laid to a fall, between 1 % and 4 % towards the outlet (the
  short piece out of a fixture apart: its trap's tail).

Read from the model each time it is asked (kept until the document changes: model/kept.py). A network that is not a
tree (a ring), or with no free end, is not worked out."""

import math

import ifcopenshell.util.element as ue

from ..core import drainage as dr
from ..core.mep import vents
from .kept import Kept
from .water_calc import _fixture_kind, _outer, _ports, _run

SYSTEMS = ("sewage", "waste")
LINK = "RamalLigacao"               # (0.731) a pipe's: from the last chamber to the public network (ramal de ligação)
# a PVC drain pipe's inner diameter (mm) by its outer one (mm) — else 94 % of it (VALUES TO CONFIRM: EN 1329)
INNER = {32: 26.0, 40: 34.0, 50: 44.0, 75: 69.0, 90: 84.0, 100: 93.6, 110: 103.6, 125: 118.6, 160: 153.6, 200: 192.2,
         250: 240.2}
# what «Dimensionar esgotos» chooses among (ifc/catalog.py), the thinnest first
SIZES = ("esgoto_40", "tubo_50", "esgoto_75", "esgoto_90", "esgoto_110", "esgoto_125", "esgoto_160", "esgoto_200")
BAD = ("thin", "narrows", "rises", "flat", "steep", "full")         # a pipe's "status" when not "" (the first found)
_KEPT = Kept()


def inner_diameter(outer):
    """m: the inner diameter of a drain pipe of outer diameter `outer` (m)."""
    mm = round(outer * 1000.0)
    return INNER.get(mm, outer * 1000.0 * 0.94) / 1000.0


def networks(doc):
    """[{"system" ("sewage" with a sewage pipe in it, else "waste"), "pipes": {guid: {...}}, "fixtures": {guid: its
    discharge l/min}, "outlet": (pipe guid, its free end's height) or None, "why": "" | "no_outlet" | "ring",
    "order": the members from the outlet upstream, "parent": {member: the one downstream of it}, "elbows": {the short
    straight piece of an elbow (0.737: ifc/services.join_run): the pipe its water goes on to}, "wide": {it: m}}] — every waste water
    network of the model. An elbow's piece is no pipe laid to a fall nor a stack: it is part of the turn, as its bends."""
    ifc = doc.ifc
    kept = _KEPT.get(doc)
    if kept is not Kept.MISS:
        return kept
    out = []
    try:
        seen = set()
        pipes = [o.id for o in doc.objects.values() if getattr(o, "is_bim", False)
                 and o.ifc_class in ("IfcPipeSegment", "IfcPipeFitting")]
        for start in pipes:
            if start in seen:
                continue
            if ifc.system_of(start) not in SYSTEMS or ifc.kind_of(start) == "pipe_piece":      # (0.739: a cleanout stands on one)
                seen.add(start)
                continue
            members = _run(ifc, start)
            seen.update(members)
            out.append(_network(doc, members))
    except RuntimeError:                                  # (the IFC still being read)
        return []
    return _KEPT.put(doc, out)


def _network(doc, members):
    ifc = doc.ifc
    inside = set(members)
    links = {g: [] for g in members}            # member -> [(neighbour guid, "pipe" | "fixture" | "free", the port's place)]
    fixtures = {}                               # fixture guid -> the member it drains into
    for g in members:
        for port in _ports(ifc.by_guid(g)):
            at = ifc._placement_si(port)[:3, 3]
            at = (float(at[0]), float(at[1]), float(at[2]))
            other = ifc.connected(port)
            owner = ifc.owner_of(other) if other is not None else None
            if owner is None:
                links[g].append((None, "free", at))
            elif owner.GlobalId in inside:
                links[g].append((owner.GlobalId, "pipe", at))
            else:
                fixtures.setdefault(owner.GlobalId, g)
                links[g].append((owner.GlobalId, "fixture", at))
    segments = {g for g in members if ifc.by_guid(g).is_a("IfcPipeSegment")}
    system = "sewage" if any(ifc.system_of(g) == "sewage" for g in segments) else "waste"
    elbows = [g for g in members if g in segments and ifc.is_elbow(g)]
    segments -= set(elbows)
    net = {"system": system, "pipes": {}, "fixtures": {}, "outlet": None, "why": "", "order": [], "parent": {},
           "elbows": {}, "wide": {}}
    ends = [(at[2], ifc.by_guid(g).id(), g) for g in segments for _o, what, at in links[g] if what == "free"]
    if not ends:
        net["why"] = "no_outlet"
        return net
    z_out, _id, root = min(ends)
    net["outlet"] = (root, z_out)
    parent, order, stack = {root: None}, [], [root]     # the tree from the outlet: each member's one downstream
    while stack:
        g = stack.pop()
        order.append(g)
        for other, what, _at in links[g]:
            if what != "pipe":
                continue
            if other in parent:
                if parent[g] != other and parent.get(other) != g:
                    net["why"] = "ring"
                continue
            parent[other] = g
            stack.append(other)
    if net["why"] == "ring":
        return net
    net["order"], net["parent"] = order, parent
    fed = {g: [] for g in members}                      # the fixtures that drain through each member
    for fixture, at in fixtures.items():
        fed[at].append(fixture)
    for g in reversed(order):
        if parent.get(g) is not None:
            fed[parent[g]] += fed[g]
    asked = {f: dr.discharge_of(_fixture_kind(ifc, f)) for f in fixtures}
    net["fixtures"] = {f: asked[f][0] for f in fixtures}
    outers, rows = {}, {}
    for g in order:
        if g not in segments:
            continue
        e = ifc.by_guid(g)
        outer = _outer(ifc, e, outers)
        qa = sum(asked[f][0] for f in fed[g])
        # its fall towards the outlet: from its far end down to the one its water leaves by
        down = next((at for other, what, at in links[g] if what == "pipe" and other == parent[g]), None)
        if down is None:                                # (the outlet's pipe: by its lowest free end)
            down = min((at for _o, what, at in links[g] if what == "free"), key=lambda p: p[2])
        ups = [at for _o, _w, at in links[g] if at is not down]
        up = max(ups, key=lambda p: math.dist(p, down)) if ups else down
        fall, run = up[2] - down[2], math.hypot(up[0] - down[0], up[1] - down[1])
        upright = run < 1e-6 or abs(fall) / run > dr.VERTICAL
        material = ue.get_material(e, should_skip_usage=True)
        category = None
        if material is not None and material.is_a("IfcMaterialProfileSet") and material.MaterialProfiles:
            category = getattr(material.MaterialProfiles[0].Material, "Category", None)
        rows[g] = {"fixtures": list(fed[g]), "qa": qa, "qc": dr.design_flow(qa), "outer": outer,
                   "inner": inner_diameter(outer) if outer else None, "upright": upright,
                   "slope": None if upright else fall / run, "category": category,
                   "tail": any(what == "fixture" for _o, what, _at in links[g]),
                   "length": math.dist(up, down), "at": (down[0], down[1]), "role": "vent", "stack": None,
                   "own_least": 0.0, "least": 0.0, "above": 0.0, "capacity": None, "status": "", "long": False}
    # from the fixtures down to the outlet: what each pipe is, the thickest that drains into it
    has_stack, above = {}, {}
    children = {g: [] for g in members}
    for g in order:
        if parent.get(g) is not None:
            children[parent[g]].append(g)
    for g in reversed(order):
        stack_up = any(has_stack.get(k, False) for k in children[g])
        thick = max((above.get(k, 0.0) for k in children[g]), default=0.0)
        row = rows.get(g)
        if row is None:                                 # (a fitting: what is upstream of it goes on down)
            has_stack[g], above[g] = stack_up, thick
            continue
        n = len(row["fixtures"])
        if n == 0:
            role = "vent"
        elif row["upright"]:
            role = "stack" if n > 1 or stack_up else "single"
        elif ifc._params(ifc.by_guid(g)).get(LINK):
            role = "link"
        elif stack_up:
            role = "collector"
        else:
            role = "single" if n == 1 else "branch"
        row["role"], row["above"] = role, thick
        has_stack[g] = stack_up or role == "stack"
        above[g] = max(thick, row["outer"] or 0.0) if n else thick
    # a stack is one pipe from its foot to its top: the upright pieces one over the other (a tee between them) — all
    # of them a stack when one is, and of one diameter
    foot = {}
    for g in order:
        row = rows.get(g)
        if row is None or not row["upright"]:
            continue
        below = parent.get(g)
        while below is not None and below not in rows:
            below = parent.get(below)
        same = below is not None and below in foot and math.dist(rows[below]["at"], row["at"]) < 0.02
        foot[g] = foot[below] if same else g
    stacks = {}
    for g, f in foot.items():
        stacks.setdefault(f, []).append(g)
    for f, pieces in stacks.items():
        if not any(rows[g]["role"] == "stack" for g in pieces):
            continue
        thick = max(rows[g]["above"] for g in pieces)
        for g in pieces:
            if rows[g]["fixtures"]:
                rows[g].update(role="stack", stack=f, above=max(rows[g]["above"], thick))
    _far_from_air(ifc, net, rows, links, children, fixtures)
    for g in order:
        row = rows.get(g)
        if row is None:
            continue
        role = row["role"]
        # (mm) the least its role asks: its fixture's, a stack's, a collector's — and no thinner than what drains in
        row["own_least"] = asked[row["fixtures"][0]][1] if role == "single" else \
            dr.MIN_STACK if role == "stack" else dr.MIN_COLLECTOR if role == "collector" else dr.MIN_LINK if role == "link" else 0.0
        row["least"] = max(row["above"] * 1000.0, row["own_least"])
        row["capacity"] = capacity(row, row["inner"])
        row["status"] = _status(row)
        net["pipes"][g] = row                           # (from the outlet upstream)
    for g in elbows:
        below = parent.get(g)
        while below is not None and below not in rows:
            below = parent.get(below)
        net["elbows"][g] = below
        net["wide"][g] = _outer(ifc, ifc.by_guid(g), outers)
    return net


def _far_from_air(ifc, net, rows, links, children, fixtures):
    """(0.731) The fixtures' own branches that are too long to run full (row["long"]): from the trap to the ventilated section —
    where they meet others' water, or an upright pipe that is open at its top."""
    airy, parent = {}, net["parent"]
    for g in reversed(net["order"]):
        row = rows.get(g)
        airy[g] = any(airy.get(k) for k in children[g]) or row is not None and row["role"] == "vent" and row["upright"] and any(
            what == "free" for _o, what, _at in links[g])
    for fixture, g in fixtures.items():
        mine, length, slopes = [], 0.0, []
        while g is not None:
            row = rows.get(g)
            if row is not None:
                if row["role"] != "single" or row["upright"] and airy[g]:
                    break
                if not row["upright"]:
                    mine.append(row)
                    length += row["length"]
                    slopes += [] if row["tail"] else [row["slope"]]
            g = parent.get(g)
        kind = _fixture_kind(ifc, fixture)
        if mine and length > vents.reach(kind, max(slopes, default=dr.SLOPE_MIN)) + 1e-6:
            for row in mine:                        # (the end at the fixture is as wide as its trap's outlet)
                row["long"] = not row["tail"]


def capacity(row, inner):
    """What a pipe (its row: role, slope, material) of inner diameter `inner` (m) carries (l/min) — a stack by its
    occupation rate, a branch of several fixtures, a collector and (0.731) a fixture's own branch too long to run full
    (row["long"]) half full at their slope (no less than 1 %: the slope is said apart) —, or None: a fixture's own branch
    of the usual length and a vent have no such limit here."""
    if not inner:
        return None
    if row["role"] == "stack":
        return dr.stack_capacity(inner * 1000.0)
    if row["role"] in ("branch", "collector", "link") or row["role"] == "single" and row.get("long") and not row["upright"]:
        slope = min(max(row["slope"] or 0.0, dr.SLOPE_MIN), dr.SLOPE_MAX)
        return dr.capacity(inner, slope, row["category"])
    return None


def _status(row):
    """"" (as it should be) or the first of BAD."""
    if row["role"] == "vent" or not row["outer"]:
        return ""
    mm = row["outer"] * 1000.0
    if mm < row["least"] - 1e-6:
        return "narrows" if row["above"] * 1000.0 > mm + 1e-6 else "thin"
    if not row["upright"] and not row["tail"]:
        if row["slope"] < -1e-6:
            return "rises"
        if row["slope"] < dr.SLOPE_MIN - 1e-6:
            return "flat"
        if row["slope"] > dr.SLOPE_MAX + 1e-6:
            return "steep"
    if row["capacity"] is not None and row["qc"] > row["capacity"] + 1e-6:
        return "full"
    return ""


def sizes(net, specs, keep=()):
    """«Dimensionar esgotos»: {pipe guid: the spec to give it} for a network worked out — `specs` the catalogue's
    drain pipes [(outer m, spec)], any order. From the fixtures down to the outlet: each pipe the thinnest that is no
    thinner than its fixture asks (a branch of one), than a stack or a collector may be, than what drains into it, and
    that carries its design flow; a vent, the size of the pipe it stands on. A pipe that serves as it is, and is no
    thicker than the one chosen, is left out. (0.724) keep: pipes that stay as they are — what they drain into is no
    thinner than they."""
    specs = sorted(specs, key=lambda s: s[0])
    if not specs or net["why"]:
        return {}
    order, parent = net["order"], net["parent"]
    children = {g: [] for g in order}
    for g in order:
        if parent.get(g) is not None:
            children[parent[g]].append(g)
    chosen, above, out = {}, {}, {}
    pipes = net["pipes"]

    def pick_for(row, least):
        for outer, spec in specs:
            if outer * 1000.0 >= least - 1e-6:
                cap = capacity(row, inner_diameter(outer))
                if cap is None or row["qc"] <= cap + 1e-6:
                    return outer, spec
        return specs[-1]

    for g in reversed(order):
        thick = max((above.get(k, 0.0) for k in children[g]), default=0.0)
        row = pipes.get(g)
        if row is None or not row["fixtures"] or (row["stack"] and row["stack"] != g):
            above[g] = thick                            # (a fitting, a vent, a stack's piece over its foot: later)
            continue
        least = max(thick * 1000.0, row["own_least"])   # (what drains in: as chosen now, not as it was)
        pick = pick_for(row, least)
        mine = [k for k in order if k in pipes and pipes[k]["stack"] == g and pipes[k]["fixtures"]] \
            if row["stack"] else [g]                    # (a stack: all its pieces as its foot)
        held = [pipes[k]["outer"] or 0.0 for k in mine if k in keep]
        if held:
            least = max(least, 1000.0 * max(held))
            pick = pick_for(row, least)
        now = row["outer"]
        serves = now is not None and now * 1000.0 >= least - 1e-6 and now <= pick[0] + 1e-9 and \
            (row["capacity"] is None or row["qc"] <= row["capacity"] + 1e-6) and \
            all(pipes[k]["outer"] is not None and abs(pipes[k]["outer"] - now) < 1e-6 for k in mine)
        for k in mine:
            if k in keep:
                chosen[k] = pipes[k]["outer"] or 0.0
                continue
            chosen[k] = now if serves else pick[0]
            if not serves:
                out[k] = pick[1]
        above[g] = max([thick] + [chosen[k] for k in mine])
    for g in order:                                     # (the vents: as the pipe they stand on)
        row = net["pipes"].get(g)
        if row is None or row["fixtures"]:
            continue
        below = parent.get(g)
        while below is not None and below not in chosen:
            below = parent.get(below)
        if g in keep:
            chosen[g] = row["outer"] or 0.0
            continue
        if below is None:
            continue
        chosen[g] = chosen[below]
        if row["outer"] is None or abs(row["outer"] - chosen[below]) > 1e-6:
            spec = next((s for outer, s in specs if abs(outer - chosen[below]) < 1e-6), None)
            if spec is not None:
                out[g] = spec
    for g, below in (net.get("elbows") or {}).items():  # (0.737: as the pipe its water goes on to)
        if g in keep or below not in chosen or abs((net["wide"].get(g) or 0.0) - chosen[below]) < 1e-6:
            continue
        spec = next((s for outer, s in specs if abs(outer - chosen[below]) < 1e-6), None)
        if spec is not None:
            out[g] = spec
    return out


def rows(doc):
    """«Esgotos: dimensionamento» — a line a pipe that fixtures drain through, by network from its outlet upstream:
    dicts with "guid", "kind" "drains", "name", "system_name", "drain_role", "fixtures_n", "qa_min", "qc_min" (l/min),
    "dn" («Ø50»), "slope_pct" (%; None upright), "fill" (% of what it carries; None with no such limit), "status"."""
    from ..i18n import lang, t
    from ..ifc.systems import SYSTEMS as names
    out = []
    for net in networks(doc):
        for guid, r in net["pipes"].items():
            if r["qa"] <= 0:
                continue
            obj = doc.get(guid)
            label = names[doc.ifc.system_of(guid) or net["system"]][2][0 if lang() == "pt" else 1]
            out.append({"guid": guid, "kind": "drains", "name": obj.name if obj is not None else "", "type": label,
                        "storey": "", "system_name": label, "drain_role": t("drain.role." + r["role"]),
                        "fixtures_n": len(r["fixtures"]), "qa_min": r["qa"], "qc_min": r["qc"],
                        "dn": "Ø{:.0f}".format(r["outer"] * 1000.0) if r["outer"] else "—",
                        "slope_pct": None if r["slope"] is None or r["tail"] else 100.0 * r["slope"],
                        "fill": 100.0 * r["qc"] / r["capacity"] if r["capacity"] else None,
                        "status": t("drain." + r["status"]) if r["status"] else t("water.ok")})
    return out


def of_pipe(doc, guid):
    """A pipe's row (see _network) and its network, or (None, None)."""
    for net in networks(doc):
        if guid in net["pipes"]:
            return net["pipes"][guid], net
    return None, None
