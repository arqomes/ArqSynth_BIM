"""(0.602) Can ArqSynth BIM run straight in Windows (not in Linux / WSL)? Each library it needs is loaded and what
fails is said — «bloqueada» when Windows' Smart App Control refuses it (an unsigned library). Run by
«ArqSynth BIM - verificar Windows.bat»; changes nothing in the computer.

    .venv\\Scripts\\python scripts\\verificar_windows.py
"""

import importlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

NEEDED = [("PySide6.QtWidgets", "a janela"), ("numpy", "os números"), ("ifcopenshell", "o IFC"),
          ("ifcopenshell.geom", "as formas do IFC (OpenCascade)"), ("shapely", "os desenhos 2D"),
          ("wgpu", "a placa gráfica"), ("pygfx", "o 3D"), ("rendercanvas.qt", "a tela 3D"),
          ("manifold3d", "as formas próprias e os diagramas")]
OPTIONAL = [("uharfbuzz", "letras do 3D (há alternativa)"), ("mitsuba", "o render realista"),
            ("rhino3dm", "ficheiros 3DM"), ("openskp", "ficheiros SKP"), ("laspy", "nuvens de pontos LAS"),
            ("pye57", "nuvens de pontos E57"), ("openpyxl", "tabelas em XLSX"), ("pxr", "USDZ"),
            ("segno", "códigos QR das fichas")]


def try_one(name):
    try:
        importlib.import_module(name)
        return None
    except Exception as exc:                                # noqa: BLE001
        text = "{}: {}".format(type(exc).__name__, exc)
        blocked = "Application Control" in text or "bloque" in text.lower() or "blocked" in text.lower()
        return ("BLOQUEADA pelo Smart App Control" if blocked else "falha") + " — " + text[:150]


def main():
    print("ArqSynth BIM no Windows — verificação ({})".format(sys.version.split()[0]))
    print()
    bad = 0
    for name, what in NEEDED:
        why = try_one(name)
        print("  [{}] {:22s} {}{}".format("ok" if why is None else "!!", name, what, "" if why is None else "\n       " + why))
        bad += why is not None
    print()
    print("Opcionais:")
    for name, what in OPTIONAL:
        why = try_one(name)
        print("  [{}] {:22s} {}{}".format("ok" if why is None else "--", name, what, "" if why is None else "\n       " + why))
    print()
    if bad:
        print("RESULTADO: ainda NÃO pode correr no Windows ({} biblioteca(s) em falta ou bloqueada(s)).".format(bad))
        print("Continue a abrir pelo «ArqSynth BIM.bat» (Linux do Windows).")
        return 1
    try:
        from arqbim.model.document import Document
        from arqbim.ifc import catalog
        from arqbim.model import bim
        doc = Document()
        wall = bim.add_wall(doc, (0.0, 0.0, 0.0), (4.0, 0.0, 0.0), catalog.BY_KEY["parede_alv_20"])
        door = bim.add_opening(doc, wall, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, wall), 1.0, -1)
        if doc.get(wall) is None or doc.get(door) is None or not len(doc.get(door).mesh.tris):
            raise RuntimeError("a parede ou a porta ficou sem forma")
        print("  [ok] uma parede com uma porta feita e desenhada")
    except Exception as exc:                                # noqa: BLE001
        print("  [!!] o programa não conseguiu fazer uma parede: {}: {}".format(type(exc).__name__, exc))
        return 1
    # (0.664) the kernel's own libraries load only when several shapes are asked for at once (the Concept's «Gerar
    # BIM»): asked for here, in a process of their own, as the program does when it opens
    from arqbim.ifc import kernel
    said = kernel.warm(wait=True) or ""
    refused = said.count("blocked")
    if "ok" in said and not refused:
        print("  [ok] o motor de geometria (as formas de várias paredes de uma vez)")
    elif "ok" in said:
        print("  [ok] o motor de geometria — o Windows recusou-o {} vez(es) e depois deixou passar; o programa "
              "volta a tentar sozinho".format(refused))
    else:
        print("  [!!] o motor de geometria está BLOQUEADO pelo Smart App Control:\n       " + said.strip()[:200])
        return 1
    print()
    print("RESULTADO: pode correr no Windows. Abra pelo «ArqSynth BIM - Windows.bat».")
    return 0


if __name__ == "__main__":
    code = main()
    sys.exit(code)
