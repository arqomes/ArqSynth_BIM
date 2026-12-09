"""Projects linked to a project (0.666): a big job is drawn block by block, each block a file of its own, and the
blocks are put together on the site in one more file — the set. A link is a block's file shown in the set as it was
last saved, where the set says it is (as professional BIM programs' linked models): never a copy, and never edited
from the set — the block is edited in its own file, and the set reads it again.

A link: the block's file (its path, and the path relative to the set's too), where the block's own origin is in the
set (`origin`, m, the program's coordinates) and turned `angle` degrees about it; the prefix its sheets get in the
set's list (`prefix`: «A» gives A-01, A-02…); what comes with the model (`brings`: its sheets, its tables, its rooms
— each chosen by the user, link by link); shown or not; pinned or not. Kept in the file beside the set's IFC (the key
"links"); the block's file itself is never written from here.

What is read of a block is a Document of its own, with nobody listening to it (as a project waiting behind another:
Document.park), kept by its file's path while that file is as it was (`document`, `stale`): two sets linking the same
block read it once. Reading is slow (an IFC): `read` does it and touches nothing (a worker thread can run it), `adopt`
makes the Document of what was read, where the window lives."""

import dataclasses
import math
import os
import uuid
from dataclasses import dataclass, field

import numpy as np

BRINGS = ("sheets", "tables", "rooms")          # what a link can bring besides the model, each on or off
LINK_PREFIX = "link:"                           # a linked element's id in the 3D view: "link:<link uid>:<GlobalId>"
STOREY_REACH = 0.01                             # m: a block's storey this near a set's storey level is on it


@dataclass
class ProjectLink:
    name: str
    path: str
    origin: tuple = (0.0, 0.0, 0.0)
    angle: float = 0.0
    prefix: str = ""
    brings: dict = field(default_factory=lambda: {k: True for k in BRINGS})
    visible: bool = True
    locked: bool = False
    uid: str = field(default_factory=lambda: uuid.uuid4().hex)

    def matrix(self, block_origin=(0.0, 0.0, 0.0)):
        """The 4×4 that takes a point of the block, as its Document has it (the program's coordinates of the block:
        its own model origin `block_origin` taken out), to where it is in the set."""
        a = math.radians(float(self.angle))
        c, s = math.cos(a), math.sin(a)
        m = np.eye(4)
        m[:3, :3] = ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))
        m[:3, 3] = m[:3, :3] @ np.asarray(block_origin, dtype=float)[:3] + np.asarray(self.origin, dtype=float)[:3]
        return m

    def moved(self, delta):
        given = np.asarray(delta, dtype=float).reshape(-1)[:3]
        d = np.zeros(3)
        d[:len(given)] = given                          # (a move in plan: its level stays)
        return dataclasses.replace(self, origin=tuple(float(c) for c in np.asarray(self.origin, dtype=float) + d))

    def turned(self, degrees, about=None):
        """Turned `degrees` more about the vertical through `about` (a point of the set; None: its own origin)."""
        o = np.asarray(self.origin, dtype=float)
        if about is not None:
            p = np.array((float(about[0]), float(about[1]), o[2]))
            a = math.radians(float(degrees))
            c, s = math.cos(a), math.sin(a)
            d = o - p
            o = p + np.array((c * d[0] - s * d[1], s * d[0] + c * d[1], d[2]))
        angle = (float(self.angle) + float(degrees) + 180.0) % 360.0 - 180.0
        return dataclasses.replace(self, origin=tuple(float(c) for c in o), angle=angle)

    def wants(self, what):
        return bool(self.brings.get(what, True))


def is_link_id(obj_id):
    return isinstance(obj_id, str) and obj_id.startswith(LINK_PREFIX)


def element_id(link, guid):
    return "%s%s:%s" % (LINK_PREFIX, link.uid, guid)


def split_id(obj_id):
    """(link uid, GlobalId) of a linked element's id, or None."""
    if not is_link_id(obj_id):
        return None
    uid, _sep, guid = obj_id[len(LINK_PREFIX):].partition(":")
    return (uid, guid) if guid else None


def next_prefix(links):
    """The first letter no link has yet for its sheets: A, B, C… (then A1, B1…)."""
    used = {c.prefix for c in links}
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    for n in range(0, 100):
        for letter in letters:
            found = letter + (str(n) if n else "")
            if found not in used:
                return found
    return ""


def clean_prefix(text):
    """A prefix as typed: no spaces round it, nothing a file name or a sheet number cannot take, 8 characters."""
    return "".join(ch for ch in str(text or "").strip() if ch.isalnum() or ch in "._")[:8]


# ---------------------------------------------------------------- the file beside the set's IFC

def to_dict(link, base_dir=None):
    data = {"name": link.name, "path": link.path, "origin": [float(c) for c in link.origin],
            "angle": float(link.angle), "prefix": link.prefix,
            "brings": {k: bool(link.brings.get(k, True)) for k in BRINGS},
            "visible": bool(link.visible), "locked": bool(link.locked), "uid": link.uid}
    if base_dir:
        try:
            data["relative"] = os.path.relpath(link.path, base_dir)
        except ValueError:                              # (another drive)
            pass
    return data


def from_dict(data, shift=(0.0, 0.0, 0.0), base_dir=None):
    try:
        path = str(data["path"])
        if base_dir and data.get("relative"):          # (the job's folder moved whole: the block beside it still)
            near = os.path.normpath(os.path.join(base_dir, str(data["relative"])))
            if os.path.exists(near) or not os.path.exists(path):
                path = near
        given = list(data.get("origin", (0.0, 0.0, 0.0)))[:3]
        given += [0.0] * (3 - len(given))
        move = list(shift)[:3] + [0.0] * (3 - len(list(shift)[:3]))
        origin = tuple(float(c) + float(s) for c, s in zip(given, move))
        brings = data.get("brings") if isinstance(data.get("brings"), dict) else {}
        link = ProjectLink(str(data.get("name") or os.path.splitext(os.path.basename(path))[0]), path, origin,
                           float(data.get("angle", 0.0)), clean_prefix(data.get("prefix", "")),
                           {k: bool(brings.get(k, True)) for k in BRINGS},
                           bool(data.get("visible", True)), bool(data.get("locked", False)))
        if data.get("uid"):
            link.uid = str(data["uid"])
        return link
    except (KeyError, TypeError, ValueError, IndexError):
        return None


# ---------------------------------------------------------------- the blocks read

class _Loaded:
    __slots__ = ("doc", "stamp")

    def __init__(self, doc, stamp):
        self.doc, self.stamp = doc, stamp


_LOADED = {}                    # the file's key (key_of) -> _Loaded


def key_of(path):
    return os.path.normcase(os.path.abspath(str(path)))


def same_file(a, b):
    return bool(a) and bool(b) and key_of(a) == key_of(b)


def stamp_of(path):
    """What says a block's file is as it was read: its IFC's size and time and its side file's — None when there is
    no IFC there."""
    from .document import sidecar_path
    try:
        info = os.stat(path)
    except OSError:
        return None
    try:
        side = os.stat(sidecar_path(path))
        beside = (side.st_size, side.st_mtime_ns)
    except OSError:
        beside = None
    return info.st_size, info.st_mtime_ns, beside


def document(path):
    """The block read from this file (a Document nobody listens to: to read, never to change), or None — not read
    yet, or its file gone."""
    found = _LOADED.get(key_of(path))
    return found.doc if found is not None else None


def missing(path):
    return stamp_of(path) is None


def stale(path):
    """The file is there and is not what was read (never read, or saved again since)."""
    now = stamp_of(path)
    if now is None:
        return False
    found = _LOADED.get(key_of(path))
    return found is None or found.stamp != now


def to_read(links):
    """The files of these links to be read (again), each once, in their order."""
    out, seen = [], set()
    for link in links:
        k = key_of(link.path)
        if k not in seen and stale(link.path):
            seen.add(k)
            out.append(link.path)
    return out


def read(path, progress=None, cancelled=None):
    """The slow part: (the file read — document.OpenedFile —, its stamp as it was when read). Touches nothing: a
    worker thread can run it."""
    from .document import read_file
    stamp = stamp_of(path)
    return read_file(path, progress=progress, cancelled=cancelled), stamp


def adopt(path, opened, stamp):
    """What was read becomes the block's Document (quick; where the window lives). Returns (the Document, the one it
    takes the place of or None — to be emptied by the caller: Document.discard, then gc.collect in that same
    thread)."""
    from .document import Document
    doc = Document()
    doc.show_file(opened)
    k = key_of(path)
    old = _LOADED.get(k)
    _LOADED[k] = _Loaded(doc, stamp)
    return doc, (old.doc if old is not None else None)


def forget(path):
    """The block read from this file let go. Returns its Document (to be emptied by the caller) or None."""
    found = _LOADED.pop(key_of(path), None)
    return found.doc if found is not None else None


def forget_unused(paths):
    """Every block read whose file is none of `paths` let go. Returns their Documents (to be emptied)."""
    keep = {key_of(p) for p in paths}
    return [_LOADED.pop(k).doc for k in [k for k in _LOADED if k not in keep]]


# ---------------------------------------------------------------- a block in the set

def placement(link):
    """The 4×4 of a link whose block is read (its own model origin in it), or None."""
    doc = document(link.path)
    if doc is None:
        return None
    return link.matrix(getattr(doc.ifc, "origin", (0.0, 0.0, 0.0)))


def storey_in_set(level, storeys):
    """The set's storey (GlobalId) a block's storey at `level` (m, in the set) belongs to: the one at that level,
    else the one whose band — from its level to the next one's — it is in; None when the set has no storeys.
    storeys: [(GlobalId, name, level)], lowest first (Document.storeys)."""
    if not storeys:
        return None
    for guid, _name, z in storeys:
        if abs(float(z) - float(level)) <= STOREY_REACH:
            return guid
    found = storeys[0][0]
    for guid, _name, z in storeys:
        if float(level) >= float(z) - STOREY_REACH:
            found = guid
    return found


def storeys_in_set(link, storeys):
    """{the block's storey GlobalId: the set's storey GlobalId (or None)} for a link whose block is read."""
    doc = document(link.path)
    if doc is None:
        return {}
    lift = float(np.asarray(link.origin, dtype=float)[2]) + float(np.asarray(doc.ifc.origin, dtype=float)[2])
    return {guid: storey_in_set(float(z) + lift, storeys) for guid, _name, z in doc.storeys()}


def elements(link):
    """The block's IFC elements drawn in the set: [(its id in the set, the block's own object)] — none while the
    block is not read."""
    doc = document(link.path)
    if doc is None:
        return []
    return [(element_id(link, o.id), o) for o in doc.objects.values() if o.is_bim]


def own_box(doc):
    """(lowest, highest corner) of a block's elements as its own Document has them, or None (nothing drawn)."""
    lo, hi = None, None
    for o in doc.objects.values():
        if not o.is_bim:
            continue
        b = o.mesh.bounds()
        if b is None:
            continue
        lo = np.asarray(b[0], dtype=float) if lo is None else np.minimum(lo, b[0])
        hi = np.asarray(b[1], dtype=float) if hi is None else np.maximum(hi, b[1])
    return None if lo is None else (lo, hi)


def box_corners(link):
    """The 8 corners of a link's block in the set — its own box, turned with it: the 4 lower ones first, round its
    footprint — or None (not read, nothing drawn)."""
    doc, m = document(link.path), placement(link)
    box = own_box(doc) if doc is not None else None
    if box is None or m is None:
        return None
    lo, hi = box
    ring = ((lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1]))
    corners = np.array([(x, y, z) for z in (lo[2], hi[2]) for x, y in ring], dtype=float)
    return corners @ m[:3, :3].T + m[:3, 3]


def bounds(link):
    """(lowest, highest corner) of a link's block in the set, or None."""
    placed = box_corners(link)
    return None if placed is None else (placed.min(axis=0), placed.max(axis=0))
