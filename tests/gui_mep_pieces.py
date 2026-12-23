"""(0.739) The networks' pieces driven in the real window: the water and the drains generated with their valves, what each is told in the
Properties, one put by hand on a pipe from there and from the Automation panel, moved along it, the fittings plain and detailed again, the
state, the Centro MEP, the tables, the drawings on a sheet, taken away — PASS / FAIL per step and a picture per step (tests/saida_gui/pecas).
Off screen, with settings and a copy of the example house of its own in a temporary folder (the owner's program, settings and files untouched):

    python tests/gui_mep_pieces.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_pecas_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "pecas")
os.makedirs(OUT, exist_ok=True)

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

_Settings = QtCore.QSettings


class _Own(_Settings):
    """The settings of this run alone, whatever name they are asked by."""

    def __init__(self, *_a):
        super().__init__(os.path.join(HOME, "definicoes.ini"), _Settings.Format.IniFormat)


QtCore.QSettings = _Own

from arqbim import i18n  # noqa: E402

i18n.set_language("pt")
from arqbim.app import create_window  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import bim, drawings, mep, mep_drawings  # noqa: E402
from arqbim.model import mep_pieces as mp  # noqa: E402

QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Discard)
app, win = create_window()
for _font in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf"):
    QtGui.QFontDatabase.addApplicationFont(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", _font))
win.resize(1536, 860)
win.show()
vp, results = win.viewport, []


def pump(ms=200):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def shot(name, widget=None):
    pump(300)
    (widget or win).grab().save(os.path.join(OUT, name + ".png"))


def check(name, ok, more=""):
    results.append(bool(ok))
    print("{}  {}{}".format("PASS" if ok else "FAIL", name, "" if ok else "  <- {}".format(more)), flush=True)


def field(name, value):
    """An input of the panel set as a hand does."""
    for row in range(auto.inputs.rowCount()):
        label = auto.inputs.itemAt(row, QtWidgets.QFormLayout.ItemRole.LabelRole)
        if label is None or label.widget() is None or label.widget().text().rstrip(":") != name:
            continue
        box = auto.inputs.itemAt(row, QtWidgets.QFormLayout.ItemRole.FieldRole).widget()
        if isinstance(box, QtWidgets.QComboBox):
            box.setCurrentIndex(box.findText(value))
        elif isinstance(box, QtWidgets.QAbstractButton):
            box.setChecked(value)
        else:
            box.setValue(value)
        return
    raise KeyError(name)


def choose(guid):
    vp.set_selection([guid])
    pump(400)


copy = os.path.join(HOME, "casa.ifc")
shutil.copy(os.path.join(ROOT, "exemplos", "Casa de teste completa.ifc"), copy)
win.open_path(copy)
for _k in range(600):
    pump(100)
    if not win.doc.loading and len(win.doc.objects) > 50:
        break
doc = win.doc
win.set_module("automation")
pump(300)
auto = win.automation_panel


def run(key, ms=900):
    """An automation chosen in the panel and its button pressed: the words it answers."""
    auto.choose("native:" + key)
    pump(150)
    auto.run_button.click()
    pump(ms)
    return auto.result.toPlainText()


def standing(kind=None):
    return sorted(e.GlobalId for e in doc.ifc.pipe_pieces() if kind is None or doc.ifc.piece_params(e.GlobalId)["kind"] == kind)


def rows():
    tree, out = win.props.tree, []

    def walk(item):
        for k in range(item.childCount()):
            child = item.child(k)
            box = tree.itemWidget(child, 1)
            out.append((child.text(0), box.text() if isinstance(box, QtWidgets.QLineEdit) else box.currentText() if isinstance(
                box, QtWidgets.QComboBox) else child.text(1)))
            walk(child)
    walk(tree.invisibleRootItem())
    return dict(out)


def close_up(name, ids, wide=1.0):
    vs = np.concatenate([doc.get(i).mesh.verts for i in ids])
    middle, r = (vs.min(axis=0) + vs.max(axis=0)) / 2, float(np.linalg.norm(vs.max(axis=0) - vs.min(axis=0)))
    way = np.array((-0.65, -0.65, 0.45))
    vp.look_at(middle + way / np.linalg.norm(way) * max(r, 0.2) * wide, middle)
    shot(name)


def heads(item, out):
    for k in range(item.childCount()):
        out.append(item.child(k).text(0))
        heads(item.child(k), out)
    return out


# ---- the networks, with their pieces (the example house has no water heater: one by the kitchen's wall)
bim.add_appliance(doc, (11.9, 3.6, 0.0), "water_heater", 90.0)
pump(500)
auto.choose("native:gerar_aguas_esgotos")
pump(200)
check("«Com registos e acessórios» está no painel, ligado", auto._editors.get("pieces") is not None and "Com registos e acessórios" in [
    auto.inputs.itemAt(r, QtWidgets.QFormLayout.ItemRole.LabelRole).widget().text().rstrip(":") for r in range(auto.inputs.rowCount())
    if auto.inputs.itemAt(r, QtWidgets.QFormLayout.ItemRole.LabelRole) is not None], sorted(auto._editors))
field("A água entra pelo", "Lado de cima da planta")
field("Os esgotos saem pelo", "Lado de baixo da planta")
undo = len(doc._undo)
auto.run_button.click()
pump(4000)
text = auto.result.toPlainText()
unread = len(mep.graph(doc).unread)                     # (the example house has gutters)
n = {k: len(standing(k)) for k in ("shutoff", "room_valve", "check", "safety", "cleanout", "cowl")}
check("registos, válvulas, bocas de limpeza e chapéu", all(n.values()), n)
check("diz o que pôs e o que falta verificar", "registo" in text and "não são de nenhum fabricante" in text, text[-800:])
check("num só passo de desfazer", len(doc._undo) - undo == 1, len(doc._undo) - undo)
fittings = [o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcPipeFitting" and doc.ifc.kind_of(o.id) == "fitting"]
check("as curvas e os tês têm as uniões", all(doc.ifc.fitting_params(g)["joint"] for g in fittings), len(fittings))
win.open_view("3d", None)
pump(700)
ids = {k: standing(k) for k in n}
heater = ids["safety"] + ids["check"]
walls = [o.id for o in doc.objects.values() if o.is_bim and not o.ifc_class.startswith(("IfcPipe", "IfcValve", "IfcFlow", "IfcStack", "IfcSanitary"))]
vp.set_hidden_elements(set(walls)) if hasattr(vp, "set_hidden_elements") else None
pump(500)
close_up("1_termoacumulador", heater, 3.0)
close_up("2_chapeu", ids["cowl"], 3.0)
close_up("3_boca_de_limpeza", ids["cleanout"][:1], 3.0)
close_up("4_registo", ids["room_valve"][:1], 4.0)
close_up("5_tudo", standing(), 1.1)
vp.set_hidden_elements(set()) if hasattr(vp, "set_hidden_elements") else None

# ---- the Properties
tee = next(g for g in fittings if doc.ifc.fitting_params(g)["form"] in ("tee", "wye"))
choose(tee)
seen = rows()
check("as Propriedades de um tê", seen.get(t("mep.props.piece")) in ("Tê", "Forquilha 45°", "Forquilha") and "Ø" in seen.get(t("mep.props.sizes"), "") and seen.get(
    t("mep.props.joint")) in [t("mep.pc.joint." + k) for k in ("ring", "glue", "press")], seen)
shot("6_propriedades_te")
choose(standing("room_valve")[0])
seen = rows()
check("as Propriedades de um registo", seen.get(t("mep.props.piece")) == t("mep.pc.kind.room_valve") and "Ø" in seen.get(t("mep.props.on_pipe"), "") and seen.get(
    t("mep.pc.closes_all")), seen)
shot("7_propriedades_registo")

# ---- by hand: from the Properties, from the panel, moved
segments = [g for g in (o.id for o in doc.objects.values() if o.ifc_class == "IfcPipeSegment") if doc.ifc.system_of(g) == "cold" and not any(
    doc.ifc.piece_params(p)["pipe"] == g for p in standing())]
long = sorted(segments, key=lambda g: -doc.ifc._pipe_line(g)[2])
choose(long[0])
box = win.props.editors.get("put_piece")
check("«Pôr neste tubo» num tubo de água", box is not None and box.findText(t("mep.pc.kind.shutoff")) > 0)
was, undo = set(standing()), len(doc._undo)
box.setCurrentIndex(box.findText(t("mep.pc.kind.shutoff")))
box.activated.emit(box.currentIndex())
pump(900)
mine = sorted(set(standing()) - was)
check("fica um registo a meio do tubo", len(mine) == 1 and doc.ifc.piece_params(mine[0])["pipe"] == long[0] and len(doc._undo) == undo + 1, (mine, len(doc._undo) - undo))
start, way, _length = doc.ifc._pipe_line(long[0])
move = np.eye(4)
move[:3, 3] = 0.12 * way + (0.0, 0.0, 0.03)
bim.transform_objects(doc, mine, move, "Mover")
pump(500)
at = doc.ifc.piece_params(mine[0])["at"]
check("movido, fica no eixo do tubo", float(np.linalg.norm(np.cross(at - start, way))) < 1e-6, at)
vp.set_selection([long[1]])
win.set_module("automation")
pump(400)
auto.choose("native:por_peca")
pump(200)
field("Peça", "Válvula de retenção")
auto.run_button.click()
pump(900)
check("o botão da Automação também põe", any(doc.ifc.piece_params(g)["pipe"] == long[1] for g in standing("check")), auto.result.toPlainText()[:300])
vp.set_selection([])
pump(200)
auto.choose("native:por_peca")
auto.run_button.click()
pump(500)
check("sem um tubo selecionado diz o que falta", t("mep.pc.err.pipe") in auto.result.toPlainText() or "elecion" in auto.result.toPlainText(), auto.result.toPlainText()[:300])

# ---- plain, and detailed again
auto.choose("native:detalhar_pecas")
pump(200)
check("as três escolhas de «Detalhar as peças»", set(auto._editors) == {"sockets", "valves", "cleanouts"}, sorted(auto._editors))
field("Uniões nas curvas e tês", False)
auto.run_button.click()
pump(1500)
check("simples quando se pede", all(doc.ifc.fitting_params(g)["joint"] is None for g in fittings), auto.result.toPlainText()[:300])
field("Uniões nas curvas e tês", True)
auto.run_button.click()
pump(1500)
check("e outra vez detalhadas", all(doc.ifc.fitting_params(g)["joint"] for g in fittings), auto.result.toPlainText()[:300])
undo = len(doc._undo)
text = run("detalhar_pecas", 900)
check("outra vez: nada muda", len(doc._undo) == undo and "já está tudo" in text, text[:300])
check("o meu registo continua lá", mine[0] in standing())
text = run("estado_pecas", 900)
check("o estado conta e não tem avisos", "0 aviso" in text and "Curva" in text or "curva" in text, text[:600])

# ---- the Centro MEP, the tables
panel = auto.show_mep_center()
pump(1200)
said = heads(panel.tree.invisibleRootItem(), [])
check("o Centro MEP tem os registos", any(s.startswith("Registos e acessórios (") for s in said) and any("corta a água a" in s for s in said), said[:60])
panel.tree.expandAll()
shot("8_centro_mep")
panel.close()
for ref in ("pipe_fittings", "pipe_pieces"):
    win.open_table(ref)
    pump(900)
    table = win.schedules_panel.table
    check("a tabela «{}»".format(t("sched.cat." + ref)), table.rowCount() > 0, table.rowCount())
    shot("9_tabela_" + ref)

# ---- the drawings
win.set_module("automation")
pump(300)
auto.choose("native:folhas_redes")
pump(200)
field("Redes", "Água fria")
auto.run_button.click()
pump(2500)
check("as folhas da água fria", bool(doc.sheets), auto.result.toPlainText()[:300])
for k, parts in enumerate((((200, 44, 80, 55), (200, 98, 80, 55)), ((190, 20, 200, 135),))):
    win.open_sheet(k)
    pump(700)
    for j, part in enumerate(parts):
        win.sheet_window.canvas.zoom_to(*part)
        pump(300)
        win.sheet_window.grab().save(os.path.join(OUT, "10_folha_{}_{}.png".format(k, j)))
ground = min(doc.storeys(), key=lambda s: s[2])[0]
net = drawings.of_view(doc, mep_drawings.PLAN, "cold|" + ground, "x").net
check("com o registo na legenda", t("mep.pc.kind.shutoff") in [x.text for x in net.legend], [x.text for x in net.legend])

# ---- away
win.open_view("3d", None)
win.set_module("automation")
pump(500)
auto.choose("native:tirar_outras")
pump(200)
field("O que tirar", t("mep.made.pieces"))
auto.run_button.click()
pump(1500)
left = standing()
check("tirar: ficam só os meus", mine[0] in left and len(left) == 2, (left, auto.result.toPlainText()[:300]))
check("e os tubos ficam como estavam", len(mep.graph(doc).unread) == unread, (len(mep.graph(doc).unread), unread))
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(1200)
check("desfazer tudo tira-as", not standing())
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
