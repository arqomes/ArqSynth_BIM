"""(0.713) Equal pieces (pedido §12): a piece's signature — its category, its plan in its own frame, its height, its
cut-outs, its material — read to a tolerance, the same for the piece turned about itself (a worktop turned round is
the same worktop) but not for the piece mirrored (a worktop in L to the left is not one to the right: its fabrication
and its installation differ). Groups of pieces of one signature; the relations between groups: mirrored, the same
type with other measures, the same measures in another material.

Pure Python + numpy; no hash of floats: the coordinates are written as whole tolerances."""

import hashlib
from dataclasses import dataclass, field

TOLERANCE = 0.005               # m: two measures this close are the same (configurable: the map's «tolerance»)


def _q(value, tol):
    return int(round(float(value) / tol))


def _ring_key(ring, tol):
    """A ring of the plan as whole tolerances, from its lowest corner, the same whatever corner it starts at and
    whichever way round it is written (counter-clockwise)."""
    pts = [(_q(x, tol), _q(y, tol)) for x, y in ring]
    if not pts:
        return ()
    area = sum(pts[k - 1][0] * pts[k][1] - pts[k][0] * pts[k - 1][1] for k in range(len(pts)))
    if area < 0:
        pts = pts[::-1]
    k = pts.index(min(pts))
    return tuple(pts[k:] + pts[:k])


def _turn(points, quarter, length, depth):
    """Points (x, y) of a plan length × depth turned `quarter` × 90° about its box (back in the positive quarter)."""
    out = []
    for x, y in points:
        L, D = length, depth
        for _ in range(quarter % 4):
            x, y, L, D = D - y, x, D, L
        out.append((x, y))
    return out


def _mirror(points, length):
    return [(length - x, y) for x, y in points]


def plan_key(outline, cutouts, length, depth, tol=TOLERANCE, mirrored=False):
    """The plan's key: the smallest of its four turns (outline and cut-outs), mirrored first when asked."""
    best = None
    rings = [list(outline)] + [list(c) for c in cutouts]
    if mirrored:
        rings = [_mirror(r, length) for r in rings]
    for quarter in range(4):
        L, D = (length, depth) if quarter % 2 == 0 else (depth, length)
        turned = [_turn(r, quarter, length, depth) for r in rings]
        key = (_q(L, tol), _q(D, tol), _ring_key(turned[0], tol), tuple(sorted(_ring_key(r, tol) for r in turned[1:])))
        if best is None or key < best:
            best = key
    return best


@dataclass
class Piece:
    """What equal pieces are told by: its id, its category, its type's name, its plan in its frame (outline, cut-out
    rings), its length, depth and height, its material(s) — and, for its own: its parts count (a composed piece)."""
    id: str
    category: str
    type_name: str
    outline: list
    cutouts: list
    length: float
    depth: float
    height: float
    material: str = ""
    parts: int = 1
    extra: str = ""             # (0.714) its parametric identity, when its model has one (a cabinet's fronts, its
    #                             shelves, its finish…): two pieces of one outline told apart by what is inside
    identity: str = ""          # (0.717) what makes it itself, whatever its plan — a steel piece's (its mark's
    #                             signature: a rafter sloping or level is the same piece), a railing's (its path's runs
    #                             and turns): its signature is this alone
    mirror_identity: str = ""   # (0.717) its mirror image's identity ("": the same — it has no left and right)


def signature(piece, tol=TOLERANCE, mirrored=False):
    """The piece's signature (a short hex text): equal for two pieces that are the same to `tol`, one turned."""
    if piece.identity:
        own = piece.mirror_identity if (mirrored and piece.mirror_identity) else piece.identity
        key = (piece.category, piece.material or "", int(piece.parts), "identity", own)
        return hashlib.sha1(repr(key).encode("utf-8")).hexdigest()[:16]
    key = (piece.category, _q(piece.height, tol), piece.material or "", int(piece.parts), piece.extra or "",
           plan_key(piece.outline, piece.cutouts, piece.length, piece.depth, tol, mirrored))
    return hashlib.sha1(repr(key).encode("utf-8")).hexdigest()[:16]


def handed(piece, tol=TOLERANCE):
    """Does the piece have a left and a right (its mirror is not itself turned)?"""
    return signature(piece, tol) != signature(piece, tol, mirrored=True)


@dataclass
class Group:
    """Pieces of one signature: `members` their ids in order; `mirror_of`: the signature of the group of their mirror
    images, when there is one; `similar`: signatures of groups of the same category and type with other measures;
    `other_material`: of groups of the same plan and height in another material."""
    signature: str
    category: str
    members: list = field(default_factory=list)
    handed: bool = False
    mirror_of: str = ""
    similar: list = field(default_factory=list)
    other_material: list = field(default_factory=list)


def group(pieces, tol=TOLERANCE, by_instance=False):
    """[Group] of pieces (in their order: a group where its first piece is). by_instance: a group a piece (a
    ficha each) — the relations still told."""
    groups, by_sig = [], {}
    sig_of = {}
    for p in pieces:
        sig = signature(p, tol)
        sig_of[p.id] = sig
        key = p.id if by_instance else sig
        g = by_sig.get(key)
        if g is None:
            g = by_sig[key] = Group(sig if not by_instance else "{}:{}".format(sig, p.id), p.category,
                                    handed=handed(p, tol))
            groups.append(g)
        g.members.append(p.id)
    first = {g.signature: next(p for p in pieces if p.id == g.members[0]) for g in groups}
    for g in groups:
        p = first[g.signature]
        mirror = signature(p, tol, mirrored=True)
        for h in groups:
            if h is g:
                continue
            q = first[h.signature]
            if g.handed and sig_of[q.id] == mirror:
                g.mirror_of = h.signature
            same_plan = (_q(p.height, tol) == _q(q.height, tol) and p.category == q.category
                         and plan_key(p.outline, p.cutouts, p.length, p.depth, tol)
                         == plan_key(q.outline, q.cutouts, q.length, q.depth, tol))
            if same_plan and (p.material or "") != (q.material or ""):
                g.other_material.append(h.signature)
            elif p.category == q.category and p.type_name and p.type_name == q.type_name and not same_plan \
                    and sig_of[q.id] != mirror:
                g.similar.append(h.signature)
    return groups


def differences(a, b, tol=TOLERANCE):
    """What differs between two pieces: [(what, a's, b's)] — length, depth, height, shape, cut-outs, material."""
    out = []
    for what, va, vb in (("length", a.length, b.length), ("depth", a.depth, b.depth), ("height", a.height, b.height)):
        if _q(va, tol) != _q(vb, tol):
            out.append((what, round(float(va), 4), round(float(vb), 4)))
    if len(a.cutouts) != len(b.cutouts):
        out.append(("cutouts", len(a.cutouts), len(b.cutouts)))
    if plan_key(a.outline, [], a.length, a.depth, tol) != plan_key(b.outline, [], b.length, b.depth, tol) and \
            not out:
        out.append(("shape", "", ""))
    if (a.material or "") != (b.material or ""):
        out.append(("material", a.material or "", b.material or ""))
    return out
