"""(0.603) The optional libraries a command needs, and what to tell when one cannot be used.

On Windows the Smart App Control blocks some libraries that are not signed (0.602: the program opens on Windows
directly). They are installed but do not load: an `ImportError` («DLL load failed»), or a half-loaded module (Mitsuba:
a NameError inside drjit). The command then says so in words — which command, which library, and to open the
program by «ArqSynth BIM.bat» (the Linux of Windows, where they load) — never the library's own error.

    usable("mitsuba")            does it load? (on Windows tried in a separate process, once a session)
    text("render")               what to tell when it does not"""

import importlib.util
import os
import subprocess
import sys

from .i18n import t

# what: (the module imported, the library's name as installed)
LIBRARIES = {
    "render": ("mitsuba", "mitsuba"),
    # (pxr and pxr.Usd load on Windows; others of its parts are blocked: all the export uses)
    "usdz": ("pxr.Usd, pxr.UsdGeom, pxr.UsdShade, pxr.UsdUtils, pxr.Sdf, pxr.Gf, pxr.Vt", "usd-core"),
    "skp": ("openskp", "openskp"),
    "3dm": ("rhino3dm", "rhino3dm"),
    "laz": ("laspy", "laspy / lazrs"),
    "e57": ("pye57", "pye57"),
}
CHECK_TIMEOUT = 90                  # s: Mitsuba takes a few seconds to load
_USABLE = {}                        # module -> bool (this session)


def on_windows():
    return os.name == "nt"


def installed(module):
    """Is it there at all (not whether it loads)? (`module` may be several, «a, b»: the first's package.)"""
    try:
        return importlib.util.find_spec(module.split(",")[0].strip().split(".")[0]) is not None
    except (ImportError, ValueError):
        return False


def usable(module):
    """Does the module load here? Not installed: False. On Linux, installed is enough (as before 0.603). On Windows it
    is imported in a separate process (a blocked library can leave this one with a half-loaded module), once."""
    if module in _USABLE:
        return _USABLE[module]
    ok = installed(module)
    if ok and on_windows():
        try:
            done = subprocess.run([sys.executable, "-c", "import " + module], capture_output=True,
                                  timeout=CHECK_TIMEOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ok = done.returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
    _USABLE[module] = ok
    return ok


BLOCKED_WORDS = ("Application Control policy has blocked", "DLL load failed")


def blocked(said):
    """(0.626) Does what a library's process said (its error text) tell that Windows blocked one of its parts — one
    that loads only when it is used (a Mitsuba plugin for glass, loaded at the first glass), after the library itself
    was found usable?"""
    return any(words in (said or "") for words in BLOCKED_WORDS)


def text(what):
    """The message for a command whose library does not load: on Windows, installed → blocked (open by WSL);
    otherwise not installed."""
    module, library = LIBRARIES[what]
    action = t("lib.what." + what)
    if on_windows() and installed(module):
        return t("lib.blocked", what=action, lib=library)
    return t("lib.missing", what=action, lib=library)
