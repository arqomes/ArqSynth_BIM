"""(0.597) A stopwatch on every step of one edit — the measuring rule of the open-source BIM programs study (docs/PLANO-ESTRUTURA-FLUIDA.md).

Document.execute / undo / redo open a record (`begin`) and close it (`end`); the steps timed meanwhile — each follow-up
of IfcCommand.do, the triangulation, each listener of the document (the 3D view, the window's panels) and the methods
`instrument` wraps — are added up by name: [ms, calls, depth]. `last` keeps the record of the last edit (the benchmark
and the status bar read it); out of an edit nothing is recorded and a wrapped method costs one test.

Nothing here changes what the program does."""

import functools
import time

_now = time.perf_counter
last = None          # Record of the last edit, or None
history = []         # the last few records (most recent last)
HISTORY = 20
_current = None
_depth = 0


class Record:
    def __init__(self, label):
        self.label = label
        self.steps = {}              # name -> [ms, calls, depth of its first call]
        self.order = []              # names in the order first seen
        self.total_ms = 0.0
        self._t0 = _now()

    def add(self, name, ms, depth):
        s = self.steps.get(name)
        if s is None:
            self.steps[name] = [ms, 1, depth]
            self.order.append(name)
        else:
            s[0] += ms
            s[1] += 1

    def top(self, n=8, depth=None):
        """The `n` slowest steps [(name, ms, calls)] (of one depth only, if given)."""
        rows = [(k, v[0], v[1]) for k, v in self.steps.items() if depth is None or v[2] == depth]
        return sorted(rows, key=lambda r: -r[1])[:n]

    def text(self, n=6):
        """One line for the status bar: «Última edição 182 ms — follow_claddings 61 · janela 40 · …»."""
        parts = ["{} {:.0f}".format(k, ms) for k, ms, _c in self.top(n) if ms >= 1.0]
        return "{} {:.0f} ms — {}".format(self.label or "edição", self.total_ms, " · ".join(parts))


def begin(label=""):
    """Start recording one edit (nested calls: the outer one only)."""
    global _current, _depth
    if _current is not None:
        return False
    _current, _depth = Record(label), 0
    return True


def end(started=True):
    global _current, last
    if not started or _current is None:
        return None
    rec, _current = _current, None
    rec.total_ms = (_now() - rec._t0) * 1000.0
    last = rec
    history.append(rec)
    del history[:-HISTORY]
    return rec


def recording():
    return _current is not None


class step:
    """with perf.step("name"): … — timed into the edit being recorded (nothing out of one)."""
    __slots__ = ("name", "t")

    def __init__(self, name):
        self.name = name

    def __enter__(self):
        global _depth
        self.t = _now() if _current is not None else None
        _depth += 1
        return self

    def __exit__(self, *exc):
        global _depth
        _depth -= 1
        if self.t is not None and _current is not None:
            _current.add(self.name, (_now() - self.t) * 1000.0, _depth)
        return False


def call(name, fn, *args, **kw):
    """fn(*args, **kw) timed as `name`."""
    if _current is None:
        return fn(*args, **kw)
    with step(name):
        return fn(*args, **kw)


def wrap(name, fn):
    @functools.wraps(fn)
    def timed(*args, **kw):
        if _current is None:
            return fn(*args, **kw)
        with step(name):
            return fn(*args, **kw)
    timed.__perf_wrapped__ = True
    return timed


def instrument(cls, names, prefix=""):
    """Wrap the methods `names` of `cls` (those it has) so that each call is timed while an edit is recorded."""
    for n in names:
        fn = cls.__dict__.get(n)
        if fn is None:
            for base in cls.__mro__[1:]:
                fn = base.__dict__.get(n)
                if fn is not None:
                    break
        if fn is None or not callable(fn) or getattr(fn, "__perf_wrapped__", False):
            continue
        setattr(cls, n, wrap(prefix + n, fn))


def listener_name(fn):
    """A short name for a document listener («Viewport._on_document_changed» → «Viewport»)."""
    owner = getattr(fn, "__self__", None)
    if owner is not None:
        return type(owner).__name__
    return getattr(fn, "__qualname__", None) or repr(fn)
