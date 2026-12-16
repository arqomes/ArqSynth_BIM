"""(0.720) Modelos de ficha — pedido AutoVisualSchedule §15: how a ficha's sheet is laid out, as data. A model is a list
of blocks, each in a box of the sheet's drawing area given in fractions (x, y, w, h — from its top left corner, 0 … 1),
so one model serves an A4 and an A3: the piece's views (fitted to their box at the largest scale they fit), its table
(the fields the model names), and what is written round them — texts with dynamic fields ({code}, {material}…, the
element's real properties as the map reads them), a field with its label, the company's logo or a picture, lines and
frames, the observations, the map's revisions, signatures, the meaning of the values' origins, the code's symbol and
fields of one's own (filled in by hand in «Completar ficha», or left blank to fill in on paper).

The twelve models the request names are given (BUILTIN); a model of one's own is a JSON file (`load` / `dump`), kept in
the suite's folder so every project uses it. Nothing here draws: model/visual_schedule.py lays the sheet out and draws
the blocks."""

import copy
import json
import re

KINDS = ("view", "table", "text", "field", "logo", "image", "line", "rect", "notes", "revisions", "signatures",
         "legend", "symbol", "custom", "qr")      # (0.721: a QR code of the piece's identification — `text`)
VIEWS = ("image", "iso", "plan", "front", "side", "location")
ALIGNS = ("left", "centre", "right")
PLACEHOLDER = re.compile(r"\{([a-z_]+(?:\.[^{}]+)?)\}")
# what a text may name besides the fields of the ficha (fields.FIELDS)
CONTEXT = ("code", "quantity", "project", "map", "date", "level", "purpose", "sheet")


def block(kind, box, **more):
    return dict({"kind": kind, "box": [float(v) for v in box]}, **more)


def _header(title, qr=False):
    """A band at the top: the logo, the title (with the code), (0.721) a QR code of the piece's identification for
    the site, the code's symbol, a line under it."""
    return [block("logo", (0.0, 0.0, 0.14, 0.09)),
            block("text", (0.16, 0.0, 0.62, 0.05), text=title, size=6.0, bold=True),
            block("text", (0.16, 0.05, 0.62, 0.04), text="{project} — {map}", size=3.5)] + \
        ([block("qr", (0.79, 0.0, 0.08, 0.095))] if qr else []) + \
        [block("symbol", (0.88, 0.0, 0.12, 0.09)),
         block("line", (0.0, 0.10, 1.0, 0.0))]


def _technical(title, views=("image", "plan", "front", "location"), level=3, extra=(), qr=False):
    """Views in a 2 × 2 grid on the left, the table on the right, the observations and the legend under it."""
    boxes = ((0.0, 0.12, 0.29, 0.40), (0.30, 0.12, 0.29, 0.40), (0.0, 0.54, 0.29, 0.40), (0.30, 0.54, 0.29, 0.40))
    out = _header(title, qr)
    out += [block("view", b, view=v) for v, b in zip(views, boxes)]
    out += [block("table", (0.61, 0.12, 0.39, 0.62), level=level),
            block("notes", (0.61, 0.76, 0.39, 0.10)),
            block("legend", (0.61, 0.88, 0.39, 0.06))]
    return out + list(extra)


def _presentation(title, fields):
    """One large picture, the main fields beside it in large letters (§16 level 1)."""
    out = _header(title)
    out += [block("view", (0.0, 0.12, 0.62, 0.88), view="image")]
    y = 0.13
    for key in fields:
        out.append(block("field", (0.65, y, 0.35, 0.07), field=key, size=4.0))
        y += 0.075
    out.append(block("view", (0.65, y + 0.01, 0.35, 0.99 - y), view="plan"))
    return out


BUILTIN = {
    "catalogo_comercial": {
        "name": ("Catálogo comercial", "Commercial catalogue"), "level": 1,
        "blocks": _presentation("{description}", ("code", "sizes", "material", "finish", "colour", "manufacturer"))},
    "apresentacao_cliente": {
        "name": ("Apresentação ao cliente", "Client presentation"), "level": 1,
        "blocks": _presentation("{code} — {description}", ("sizes", "material", "finish", "colour", "quantity"))},
    "consulta_precos": {
        "name": ("Consulta de preços", "Request for prices"), "level": 2,
        "blocks": _technical("Consulta de preços — {code}", ("image", "plan", "front", "location"), 2, extra=[
            block("custom", (0.0, 0.955, 0.24, 0.045), label="Preço unitário"),
            block("custom", (0.25, 0.955, 0.24, 0.045), label="Prazo de entrega"),
            block("custom", (0.50, 0.955, 0.24, 0.045), label="Validade da proposta")])},
    "mapa_carpintarias": {
        "name": ("Mapa de carpintarias", "Joinery schedule"), "level": 3,
        "blocks": _technical("Carpintarias — {code} {description}")},
    "mapa_serralharias": {
        "name": ("Mapa de serralharias", "Metalwork schedule"), "level": 3,
        "blocks": _technical("Serralharias — {code} {description}")},
    "mapa_bancadas": {
        "name": ("Mapa de bancadas", "Worktop schedule"), "level": 3,
        "blocks": _technical("Bancadas — {code} {description}")},
    "mapa_vaos": {
        "name": ("Mapa de vãos", "Door and window schedule"), "level": 3,
        "blocks": _technical("Vãos — {code} {description}")},
    "ficha_tecnica": {
        "name": ("Ficha técnica", "Technical sheet"), "level": 3,
        "blocks": _technical("Ficha técnica — {code}")},
    "ficha_fabrico": {
        "name": ("Ficha de fabrico", "Fabrication sheet"), "level": 4,
        "blocks": _header("Ficha de fabrico — {code} {description}", qr=True) + [
            block("view", (0.0, 0.12, 0.29, 0.30), view="iso"),
            block("view", (0.30, 0.12, 0.29, 0.30), view="plan"),
            block("view", (0.0, 0.44, 0.29, 0.30), view="front"),
            block("view", (0.30, 0.44, 0.29, 0.30), view="side"),
            block("table", (0.61, 0.12, 0.39, 0.62), level=4),
            block("notes", (0.61, 0.76, 0.39, 0.10)),
            block("revisions", (0.0, 0.77, 0.59, 0.10)),
            block("signatures", (0.0, 0.89, 1.0, 0.11), roles=["Desenhou", "Verificou", "Aprovou"])]},
    "ficha_instalacao": {
        "name": ("Ficha de instalação", "Installation sheet"), "level": 3,
        "blocks": _technical("Ficha de instalação — {code}", ("location", "plan", "front", "image"), 3, qr=True, extra=[
            block("signatures", (0.0, 0.955, 0.59, 0.045), roles=["Instalado por", "Data"])])},
    "mapa_manutencao": {
        "name": ("Mapa de manutenção", "Maintenance schedule"), "level": 2,
        "blocks": _technical("Manutenção — {code} {description}", ("image", "location", "plan", "front"), 2, qr=True, extra=[
            block("custom", (0.0, 0.955, 0.19, 0.045), label="Periodicidade"),
            block("custom", (0.20, 0.955, 0.19, 0.045), label="Operações"),
            block("custom", (0.40, 0.955, 0.19, 0.045), label="Responsável")])},
    "personalizado": {
        "name": ("Mapa personalizado", "Custom schedule"), "level": 3,
        "blocks": _technical("{code} — {description}")},
}
# the models a purpose of a map takes when none is chosen: none — the ficha laid out as before (0.713)
DEFAULT = ""


def names(lang="pt"):
    """[(key, name)] of the given models, in the request's order."""
    k = 0 if lang == "pt" else 1
    return [(key, m["name"][k]) for key, m in BUILTIN.items()]


def get(key, own=None):
    """A model by its key — given, or one of `own` ({key: model}) — a copy; None."""
    found = (own or {}).get(key) or BUILTIN.get(key)
    return copy.deepcopy(found) if found else None


def check(model):
    """A model made right, or ValueError: its blocks of known kinds in boxes inside the sheet."""
    if not isinstance(model, dict) or not isinstance(model.get("blocks"), list):
        raise ValueError("blocks")
    out = []
    for b in model["blocks"]:
        if not isinstance(b, dict) or b.get("kind") not in KINDS:
            raise ValueError("kind: {}".format(b.get("kind") if isinstance(b, dict) else b))
        box = [float(v) for v in b.get("box") or ()]
        if len(box) != 4 or min(box) < -1e-9 or box[0] + box[2] > 1.0 + 1e-6 or box[1] + box[3] > 1.0 + 1e-6:
            raise ValueError("box: {}".format(b.get("box")))
        if b["kind"] == "view" and b.get("view") not in VIEWS:
            raise ValueError("view: {}".format(b.get("view")))
        if b["kind"] == "text" and not isinstance(b.get("text"), str):
            raise ValueError("text")
        out.append(dict(b, box=box))
    level = model.get("level")
    if level is not None and int(level) not in (1, 2, 3, 4):
        raise ValueError("level")
    return dict(model, blocks=out)


def dump(model):
    return json.dumps(dict(model, format="arqsynth-modelo-ficha", version=1), ensure_ascii=False, indent=1)


def load(text):
    data = json.loads(text)
    if data.get("format") != "arqsynth-modelo-ficha":
        raise ValueError("format")
    data.pop("format", None)
    data.pop("version", None)
    return check(data)


def filled(text, values):
    """A text's {placeholders} filled from `values` ({name: text}); a name not known stays «[por definir]»-free: the
    empty string."""
    return PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), "")), str(text or "")).strip(" —-")


def custom_fields(model):
    """The labels of a model's fields of its own («custom» blocks) — filled in by hand in «Completar ficha»."""
    return [b.get("label") for b in (model or {}).get("blocks") or () if b.get("kind") == "custom" and b.get("label")]
