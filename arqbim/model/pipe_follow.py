"""(0.750) Pipes moved by hand in the project: what is joined to them goes along (ifc/pipe_follow.py; docs/ARQSYNTH_AUTOMEP.md §7-U), and why
not, in words, when it cannot."""

import json
import math

import numpy as np

from ..core import pipe_moves as pm
from ..ifc.edit import EditRefused
from ..i18n import decimal_sep, t
from ..core.units import format_length


class PipeRefused(EditRefused):
    """A move the networks cannot follow; its text is ready to be shown."""

    def __init__(self, why, text):
        super().__init__("pipe_" + why)
        self.args = (text,)


def _name(doc, guid):
    e = doc.ifc.by_guid(guid) if guid is not None else None
    return (e.Name or e.is_a()) if e is not None else "—"


def refusal(doc, exc, distance):
    """A PipeRefused for a core.pipe_moves.Stuck. distance: m the pipe was to move."""
    say = lambda m: format_length(m, decimal_sep())    # noqa: E731
    name = _name(doc, exc.pipe)
    room = math.floor(100.0 * distance * (exc.most or 0.0) + 1e-6) / 100.0
    if exc.why == "rises" and room >= 0.01:
        return PipeRefused("rises", t("pipe.rises.most", name=name, d=say(room)))
    if exc.why == "short":
        beyond = "" if exc.least is None else t("pipe.short.beyond", d=say(math.ceil(100.0 * exc.least - 1e-6) / 100.0))
        return PipeRefused("short", (t("pipe.short.most", name=name, d=say(room)) if room >= 0.01 else t("pipe.short", name=name)) + beyond)
    if exc.why == "held":
        at = _name(doc, getattr(exc.at, "held", None))
        if exc.least is not None and distance < exc.least:
            return PipeRefused("held", t("pipe.held.least", name=name, at=at, d=say(math.ceil(100.0 * exc.least - 1e-6) / 100.0)))
        return PipeRefused("held", t("pipe.held", name=name, at=at))
    return PipeRefused(exc.why, t("pipe." + exc.why, name=name))


def of_moves(doc, moves):
    """(what of `moves` — [(GlobalId, 4x4)] — is left to be moved each by itself, the Follow of the pipes among them or None). Only for
    moves with no turn: turned pipes go by themselves, as they always did."""
    ifc = doc.ifc
    if not any(ifc.is_run(g) for g, _m in moves) or not all(np.allclose(np.asarray(m)[:3, :3], np.eye(3), atol=1e-9) for _g, m in moves):
        return moves, None
    moved = {g: np.asarray(m, float)[:3, 3] for g, m in moves}
    try:
        follow = ifc.follow_move(moved)
    except pm.Stuck as exc:
        raise refusal(doc, exc, max(pm.size_of(v) for v in moved.values())) from exc
    return [(g, m) for g, m in moves if not ifc.is_run(g)], follow


def make(doc, ifc, follow, language, distance):
    try:
        changed = ifc.apply_follow(follow, language)
    except pm.Stuck as exc:
        raise refusal(doc, exc, distance) from exc
    mark(ifc, follow, follow.net.moved)
    return changed


def went(ifc, follow):
    """{a pipe that follows: its axis before} — (0.752) the straight pieces of the elbows that went along too."""
    from . import mep_water as mw
    moves = follow.moves
    out = {g: mw.axis_of(*follow.net.line(g)) for g in dict.fromkeys([*moves.ends, *moves.swung]) if ifc.by_guid(g) is not None}
    for joint, w in [*moves.joints, *((j, w) for j, w, corner in moves.remade if corner is None)]:
        for g in joint.items:
            e = ifc.by_guid(g)
            if e is not None and e.is_a("IfcPipeSegment") and g not in out:
                a, b, _z = ifc.segment_params(g)
                out[g] = mw.axis_of(a - w, b - w)
    return out


def mark(ifc, follow, by_hand):
    """The program's own pipes of water and drainage that only went behind those moved by hand (`by_hand`: GlobalIds) are written so: the
    network is one changed by hand, but a fixture's branch among them is still the program's, to be made again when the fixture moves
    (mep_update). A pipe the architect had moved himself stays his, and so do those that meet in a corner he moved."""
    from . import mep_water as mw
    moves, net = follow.moves, follow.net
    his = set(by_hand)
    for joint in [*(j for j, _w in moves.joints), *(j for j, _w, _c in moves.remade), *(j.joint for j in moves.jogs if j.joint is not None)]:
        if his & set(joint.items):
            his |= {*joint.items, *(g for g, _side in joint.arms)}
    levels, behind = {g: float(z) for g, _n, z in ifc.storeys()}, set()
    for g, was in went(ifc, follow).items():
        e = ifc.by_guid(g)
        stamp = mw.stamp_of(ifc, e) if ifc.system_of(g) in mw.SYSTEMS else None
        if stamp is None or g in his:
            continue
        if mw._moved(ifc, g, stamp, levels, was) and not mw.followed(ifc, g, stamp, levels, was):
            continue
        behind.add(g)
        if mw._moved(ifc, g, stamp, levels):
            _write(ifc, e, {**stamp, "f": _here(ifc, g, levels)})
    for g, like in net.made.items():
        e, stamp = ifc.by_guid(g), mw.stamp_of(ifc, ifc.by_guid(like)) if ifc.system_of(like) in mw.SYSTEMS else None
        if e is None or stamp is None:
            continue
        new = {"state": mw.STATE}
        if e.is_a("IfcPipeSegment"):                    # (it is where the program made none: the network stays one changed by hand)
            new.update({k: stamp[k] for k in ("ax", "z") if k in stamp}, **({"f": _here(ifc, g, levels)} if like in behind else {}))
        _write(ifc, e, new)


def _here(ifc, guid, levels):
    from . import mep_water as mw
    return {"ax": mw._axis(ifc, guid), "z": round(levels.get(ifc.storey_of(guid), 0.0), 4)}


def _write(ifc, element, stamp):
    from . import mep_water as mw
    ifc._set_params(element, {mw.STAMP: json.dumps(stamp, sort_keys=True)})
