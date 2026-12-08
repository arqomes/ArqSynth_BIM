"""Where the program keeps its own files (0.77): the log, the geometry cache, the local copies of shared
projects — in a folder named after the brand, "ArqSynth BIM". Until 0.76 it was "ArqBIM": that folder is
renamed once, the first time (everything in it kept); if it cannot be (in use), it goes on being used."""

import os

FOLDER = "ArqSynth BIM"
LEGACY_FOLDER = "ArqBIM"


_THERE = set()                  # (0.658) the brand's folders seen there: not asked of the disk again


def user_dir(base, *parts):
    """`base`/ArqSynth BIM/parts…, made from `base`/ArqBIM when only that one is there."""
    new, old = os.path.join(base, FOLDER), os.path.join(base, LEGACY_FOLDER)
    if new in _THERE:               # (0.658: asked on every click's Properties — the rules' folder — 13 times)
        return os.path.join(new, *parts)
    if os.path.exists(new):
        _THERE.add(new)
    elif os.path.isdir(old):
        try:
            os.rename(old, new)
        except OSError:                       # (open in another window of the program: keep using it)
            return os.path.join(old, *parts)
    return os.path.join(new, *parts)


def local_base():
    """The user's application data folder (Windows' LOCALAPPDATA; the home folder elsewhere)."""
    return os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")


def concept_library():
    """(0.661) The file of the user's own Concept typologies and room templates (ARQSYNTH_HOME's when set: the
    tests' own folder)."""
    home = os.environ.get("ARQSYNTH_HOME")
    if home:
        return os.path.join(home, "concepcao", "tipologias.json")
    return user_dir(local_base(), "concepcao", "tipologias.json")
