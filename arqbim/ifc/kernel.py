"""(0.664) Calls into IfcOpenShell's geometry kernel, where Windows may refuse one of its parts.

The kernel's libraries (OpenCascade and the kernel's own plug-ins) are loaded only when a shape is first asked for —
not when `ifcopenshell.geom` is imported. On Windows the Smart App Control decides on each unsigned library when it is
loaded, by asking Microsoft's service: the first load may be refused («An Application Control policy has blocked this
file») and the next one, moments later, accepted (seen on 2026-12-09: the first «Gerar BIM» of a session failed with
`boost::dll::shared_library::load() failed`, the second went well).

    call(fn)         fn() — tried again a few times when Windows blocked a library; KernelBlocked when it stays so
    warm()           (Windows) the kernel's libraries loaded once in a process of their own, when the program opens:
                     Windows' decision is asked for before the first wall, not in the middle of a command

Nothing here changes a setting of the computer."""

import logging
import os
import subprocess
import sys
import time

BLOCKED_WORDS = ("Application Control policy has blocked", "shared_library::load() failed", "DLL load failed")
WAITS = (0.4, 1.2, 2.5)             # s before each new try (4 tries in all: about 4 s at most)
CODE = "kernel_blocked"

log = logging.getLogger("arqbim.ifc")


class KernelBlocked(RuntimeError):
    """Windows went on refusing a library of the geometry kernel. `code` is what a command's Result says
    (model/commands.run); its text is for the architect (i18n «lib.kernel_blocked»)."""
    code = CODE


def blocked(exc):
    """Does this error say that Windows refused a library (not that a shape could not be made)?"""
    text = str(exc)
    return any(words in text for words in BLOCKED_WORDS)


def _words():
    try:
        from ..i18n import t
        return t("lib.kernel_blocked")
    except Exception:                                   # noqa: BLE001 (no texts: the plain words)
        return "Windows blocked a library of the geometry engine. Try again; if it goes on, open the program by " \
               "«ArqSynth BIM.bat»."


def call(fn, waits=None, sleep=None):
    """fn() into the geometry kernel. An error that says Windows blocked a library: tried again after each of
    `waits` (WAITS, as it is when called); still blocked: KernelBlocked (the library's own words kept as its
    cause). Any other error goes on as it is."""
    waits = WAITS if waits is None else waits
    sleep = time.sleep if sleep is None else sleep
    tries = 0
    while True:
        try:
            return fn()
        except RuntimeError as exc:
            if not blocked(exc):
                raise
            if tries >= len(waits):
                log.error("geometry kernel blocked after %d tries: %s", tries + 1, exc)
                raise KernelBlocked(_words()) from exc
            log.warning("geometry kernel blocked (try %d): %s — trying again", tries + 1, exc)
            sleep(waits[tries])
            tries += 1


# what the separate process runs: two walls made and their shapes asked of the iterator (several threads) and of
# create_shape — the two ways the program asks for shapes, which between them load every library of the kernel
_WARM = r"""
import ifcopenshell, ifcopenshell.geom
import ifcopenshell.api.project, ifcopenshell.api.root, ifcopenshell.api.unit
import ifcopenshell.api.context, ifcopenshell.api.geometry
f = ifcopenshell.api.project.create_file(version="IFC4")
ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject")
ifcopenshell.api.unit.assign_unit(f)
model = ifcopenshell.api.context.add_context(f, context_type="Model")
body = ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Body",
                                            target_view="MODEL_VIEW", parent=model)
walls = []
for k in range(2):
    wall = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall")
    rep = ifcopenshell.api.geometry.add_wall_representation(f, context=body, length=1.0, height=1.0, thickness=0.1)
    ifcopenshell.api.geometry.assign_representation(f, product=wall, representation=rep)
    ifcopenshell.api.geometry.edit_object_placement(f, product=wall)
    walls.append(wall)
settings = ifcopenshell.geom.settings()
for attempt in range(4):
    try:
        it = ifcopenshell.geom.iterator(settings, f, 2, include=walls)
        n = 0
        if it.initialize():
            while True:
                n += 1
                if not it.next():
                    break
        ifcopenshell.geom.create_shape(settings, walls[0])
        print("ok", n)
        break
    except RuntimeError as exc:
        print("blocked", attempt, exc)
        import time
        time.sleep(1.0)
"""


def warm(wait=False):
    """(Windows only) The kernel's libraries loaded in a process of their own, so that Windows decides on them now.
    Never in the way: started and left (wait: its output, for the tests and «verificar Windows»). Returns the
    process's text when waited for, else None."""
    if os.name != "nt" and not wait:
        return None
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if wait:
            done = subprocess.run([sys.executable, "-c", _WARM], capture_output=True, text=True, timeout=120,
                                  creationflags=flags)
            return (done.stdout or "") + (done.stderr or "")
        subprocess.Popen([sys.executable, "-c", _WARM], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, creationflags=flags)
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("geometry kernel not warmed: %s", exc)
    return None
