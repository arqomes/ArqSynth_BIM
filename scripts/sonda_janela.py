"""(0.597) The everyday edits measured in the real window — the 3D view AND the window's panels (Properties, Navigator,
types, schedules…), which scripts/benchmark.py (the 3D view alone, off screen) leaves out.

    python scripts/sonda_janela.py [ficheiro.ifc]      (default: benchmark/modelos/edificio_pequeno.ifc)

Run in Linux (WSL) with the program's environment (scripts/arqbim_wsl.sh), with the owner's ArqSynth closed: a window
opens on the screen for a minute. For each edit: the time until the edit returns (everything the document's listeners
do at once), the longest pause of the window in the 0,6 s after it (what is left for later: timers…), and the slowest
steps (core/perf.py). Writes benchmark/janela.md (appended) and prints it."""

import datetime
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TMPDIR", "/tmp"), "arqbim_bench_cache"))
os.environ.setdefault("ARQBIM_RECENT_GROUP", "recentes_dos_testes")

from PySide6 import QtCore, QtWidgets  # noqa: E402

from arqbim import __version__  # noqa: E402
from arqbim.app import create_window  # noqa: E402
from arqbim.core import perf  # noqa: E402
from arqbim.core.transform import translation  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim  # noqa: E402

QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Discard)
now = time.perf_counter


def main():
    path = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else
                           os.path.join(ROOT, "benchmark", "modelos", "edificio_pequeno.ifc"))
    app, win = create_window()
    win.resize(1280, 740)
    win.show()

    busy = [0.0]

    def pump(ms):
        """Events handled for `ms`; the longest single round (the window not answering), in ms. (0.658) busy[0]: all
        the rounds' time together (the work done after the edit returned — put off is not saved)."""
        end, worst, total = now() + ms / 1000.0, 0.0, 0.0
        while now() < end:
            t = now()
            app.processEvents()
            took = now() - t
            worst = max(worst, took)
            total += took
            time.sleep(0.002)
        busy[0] = total * 1000.0
        return worst * 1000.0

    t = now()
    win.open_path(path, remember=False)
    pump(300)
    # (0.658) since 0.646 a file opens as a project of its own: the window's document and view are its, read again
    while win.doc.loading or win.viewport.bim.pending() or win.viewport._seam_queue:
        pump(100)
        if now() - t > 300:
            break
    opened_s = now() - t
    pump(1500)
    doc, vp = win.doc, win.viewport

    walls = [o.id for o in doc.objects.values() if o.is_bim and doc.ifc.kind_of(o.id) == "wall"]
    single = [g for g in walls if doc.ifc.group_of(g) is None]
    windows = [o.id for o in doc.objects.values() if o.is_bim and doc.ifc.kind_of(o.id) == "window"]
    door = catalog.OPENING_BY_KEY["porta_80"]
    rows = []

    def run(name, fn, repeats=4):
        syncs, laters, afters, rec = [], [], [], None
        for k in range(repeats + 1):
            pump(200)
            t0 = now()
            fn(k)
            sync = (now() - t0) * 1000.0
            later = pump(600)
            if k:
                syncs.append(sync)
                laters.append(later)
                afters.append(busy[0])
                rec = perf.last
        mid = lambda v: sorted(v)[len(v) // 2]           # noqa: E731
        rows.append((name, mid(syncs), mid(laters), mid(afters), rec))

    wall = single[0] if single else walls[0]
    run("Selecionar uma parede (Propriedades)", lambda k: (perf.begin("Selecionar"), vp.set_selection(
        {walls[k % len(walls)]}), app.processEvents(), perf.end()))
    run("Pôr uma porta numa parede", lambda k: bim.add_opening(doc, wall, door, bim.wall_frame(doc, wall),
                                                              1.0 + 1.0 * k, -1))
    run("Desfazer / refazer", lambda k: doc.redo() if k % 2 else doc.undo())
    run("Alongar a parede (pega da ponta)", lambda k: bim.resize_wall(doc, wall, at_end=0.05))
    run("Mover a parede 10 cm", lambda k: bim.transform_objects(
        doc, [wall], translation((0.1 if k % 2 == 0 else -0.1, 0.0, 0.0)), "Mover"))
    if windows:
        win_id = windows[len(windows) // 2]
        run("Mover uma janela (grupo)", lambda k: bim.move_filling(doc, win_id, s=1.0 + 0.1 * (k % 2)))

    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = ["## {} — ArqSynth BIM {} — {} (janela real)".format(stamp, __version__, os.path.basename(path)), "",
             "Aberto em {:.1f} s; {} elementos.".format(opened_s, sum(1 for o in doc.objects.values() if o.is_bim)),
             "", "| Edição | Até voltar | Pausa depois | Trabalho depois (soma) | Passos mais lentos (ms) |",
             "|---|---|---|---|---|"]
    for name, sync, later, after, rec in rows:
        steps = " · ".join("{} {:.0f}{}".format(s, ms, "" if c == 1 else " ×{}".format(c))
                           for s, ms, c in (rec.top(9) if rec else []) if ms >= 1.0)
        lines.append("| {} | {:.0f} ms | {:.0f} ms | {:.0f} ms | {} |".format(name, sync, later, after, steps))
    text = "\n".join(lines) + "\n"
    out = os.path.join(ROOT, "benchmark", "janela.md")
    with open(out, "a", encoding="utf-8") as fh:
        fh.write(text + "\n")
    print(text, flush=True)
    doc.modified = False
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
