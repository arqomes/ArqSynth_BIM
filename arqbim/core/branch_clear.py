"""Where the water branches of one fixture leave their pipes (0.749), so that they go neither through one another nor through what
stands by: the riser in the corner, the stack, the fixture's own drain. Pure: no model in it.

A water branch comes down (or up) from its pipe to the inlet's height and goes in to it. It leaves the pipe right over the inlet — but
its tee needs room, and beside a riser it is a hand further on: the cold's could then come down just where the hot water goes in, behind
it. Both places are chosen together: the nearest to right over that clear everything. When right over clears, nothing changes."""

from dataclasses import dataclass, field

import numpy as np

REACH, STEP = 0.40, 0.01        # m: how far along the pipe a branch may leave it from right over its inlet, and in what steps
ROOM, LEAST = 0.04, 0.012       # m free between two pipes: for a hand and for the pieces on them — and, where there is not so much, at the least
HIT = 0.003                     # m free, less than which one is told to go through the other (what it is asked before anything is moved)
OVER = 0.005                    # m: this near, it comes down right over its inlet
LEVEL = 0.02                    # m: a pipe this near the inlet's height goes straight in to it


@dataclass
class Want:
    """A branch to be made: where it goes in, where it leaves its pipe and the way that one goes; from where to where along it there is room for a tee."""
    at: np.ndarray
    point: np.ndarray
    way: np.ndarray
    radius: float
    spans: list = field(default_factory=list)       # [(from, to)] m along the pipe, from right over: a piece of it each
    pipes: list = field(default_factory=list)       # [(a, b, radius)] what it is to keep clear of
    beside: float = 0.0                             # (0.752) m: coming down nearer than this to where it goes in, there is no room to turn in to it


def gaps(a, b, c, d):
    """The least distance between the segments a-b and c-d (…, 3), each with each as numpy lays them side by side."""
    u, v, w = b - a, d - c, a - c
    uu, vv = np.maximum((u * u).sum(-1), 1e-12), np.maximum((v * v).sum(-1), 1e-12)
    uv, uw, vw = (u * v).sum(-1), (u * w).sum(-1), (v * w).sum(-1)
    wide = uu * vv - uv * uv
    s = np.where(wide > 1e-12, np.clip((uv * vw - uw * vv) / np.where(wide > 1e-12, wide, 1.0), 0.0, 1.0), 0.0)
    t = (uv * s + vw) / vv
    s = np.where(t < 0.0, np.clip(-uw / uu, 0.0, 1.0), np.where(t > 1.0, np.clip((uv - uw) / uu, 0.0, 1.0), s))
    t = np.clip(t, 0.0, 1.0)
    return np.linalg.norm(w + s[..., None] * u - t[..., None] * v, axis=-1)


def pieces(want, moves):
    """What a branch is made of for each of the moves: (starts, ends), (len(moves), 2, 3) — the one down, the one in to the inlet."""
    q = want.point + np.multiply.outer(np.asarray(moves, float), want.way)
    corner = q.copy()
    if abs(float(want.point[2]) - float(want.at[2])) >= LEVEL:
        corner[:, 2] = want.at[2]
    return np.stack((q, corner), 1), np.stack((corner, np.broadcast_to(want.at, corner.shape)), 1)


def _free(want, moves):
    """m free, for each of the moves, between a branch and what it is to keep clear of."""
    if not want.pipes:
        return np.full(len(moves), np.inf)
    a, b = pieces(want, moves)
    c, d, r = (np.array(v, float) for v in zip(*want.pipes))
    return (gaps(a[:, :, None], b[:, :, None], c, d) - r - want.radius).min((1, 2))


def _between(one, moves, two, others):
    """m free between two branches, for each of the moves of one with each of the other's."""
    (a, b), (c, d) = pieces(one, moves), pieces(two, others)
    return (gaps(a[:, None, :, None], b[:, None, :, None], c[None, :, None], d[None, :, None]) - one.radius - two.radius).min((2, 3))


def _moves(want):
    """The places a branch may leave its pipe from, m along it from right over: the nearest first."""
    n = int(round(REACH / STEP))
    out = [k * STEP for k in range(-n, n + 1) if not k or any(low - 1e-9 <= k * STEP <= high + 1e-9 for low, high in want.spans)]
    if want.beside and abs(float(want.point[2]) - float(want.at[2])) >= LEVEL:
        off = [float(np.linalg.norm((want.point + want.way * s - want.at)[:2])) for s in out]
        out = [s for s, far in zip(out, off) if not s or far <= OVER or far >= want.beside]
    return np.array(sorted(out, key=lambda s: (round(abs(s), 6), s)))


def choose(wants):
    """How far along its pipe each branch leaves it from where it was to (0: there): the least that clears everything — with room for a
    hand, or at the least —, and where nothing does, what goes through the fewest things."""
    if len(wants) > 2:                                              # (no fixture of ours has a third: one after another)
        out = choose(wants[:2])
        for want in wants[2:]:
            for one, s in zip(wants, out):
                a, b = pieces(one, [s])
                want.pipes = want.pipes + [(a[0, k], b[0, k], one.radius) for k in range(2)]
            out += choose([want])
        return out
    if not wants:
        return []
    still = [0.0] * len(wants)
    if all(_free(w, [0.0])[0] >= HIT for w in wants) and (len(wants) < 2 or _between(wants[0], [0.0], wants[1], [0.0])[0, 0] >= HIT):
        return still
    moves = [_moves(w) for w in wants]
    free = [_free(w, m) for w, m in zip(wants, moves)]
    if len(wants) == 1:
        cost, apart = np.abs(moves[0]), np.full(len(moves[0]), np.inf)
        clear = [free[0]]
    else:
        cost, apart = np.abs(moves[0])[:, None] + np.abs(moves[1])[None], _between(wants[0], moves[0], wants[1], moves[1])
        clear = [np.broadcast_to(free[0][:, None], cost.shape), np.broadcast_to(free[1][None], cost.shape)]
    hits = None
    for gap in (ROOM, LEAST):
        hits = sum((f < gap).astype(int) for f in (*clear, apart))
        if (hits == 0).any():
            break
    best = np.unravel_index(int(np.argmin(hits * 1e3 + np.round(cost, 6))), cost.shape)
    return [float(m[k]) for m, k in zip(moves, best)]