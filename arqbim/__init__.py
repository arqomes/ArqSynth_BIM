"""ArqSynth BIM (until 0.76: ArqBIM): native-IFC BIM modeller (standalone desktop app).

    core/    pure logic: units, polygon meshes, sketch geometry, inferences (no UI, no GPU)
    model/   the open document and its undo/redo commands
    ifc/     the IFC model (the only package that imports IfcOpenShell)
    render/  GPU viewport (wgpu via pygfx), kept behind one class so it can be replaced
    tools/   interactive tools (Select, Line, Rectangle, Push/Pull, Move, Rotate, Tape, Wall, Slab, Door, Window)
    ui/      Qt main window, toolbar, status bar, properties panel
"""

import os as _os

__version__ = "0.670.0"

# (0.603) Without a screen (the "offscreen" platform: the MCP's drawings, the realistic render's helper, the tests) Qt
# on Windows finds no fonts of its own and small texts come out blank — a title block's grey «‹Dono de obra›» at 4 px.
# Its fonts' folder is the system's. (The "windows" platform, the program's window, does not read this.)
if _os.name == "nt" and not _os.environ.get("QT_QPA_FONTDIR"):
    _fonts = _os.path.join(_os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    if _os.path.isdir(_fonts):
        _os.environ["QT_QPA_FONTDIR"] = _fonts
