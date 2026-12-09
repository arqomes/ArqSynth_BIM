"""(0.674) The program's own automations (docs/ARQSYNTH_AUTOMATION_ROADMAP.md §3): flows made only of commands that
exist, there from the first day, in every project. They are not files: they cannot be changed or deleted — the
library duplicates one into the user's own to change it.

What a phase of the project wants (which rows of dimensions, the sheets' paper) is not written here: each reads it
from the documentation profile in use ({"$profile": …}), with the value that was the program's until now as its
default."""

import copy

from . import flow as flows

_SCOPE = {"type": "string", "enum": ["all", "storey"], "default": "all",
          "title": ("Onde", "Where"),
          "labels": {"all": ("Todos os pisos", "Every storey"), "storey": ("O piso ativo", "The active storey")}}
_ALL = {"input": "scope", "op": "eq", "value": "all"}
_ONE = {"input": "scope", "op": "eq", "value": "storey"}
_ACTIVE = [{"$context": "storey"}]
_EXTERIOR = {"rows": {"$profile": "dimensions.rows", "default": ["openings", "walls", "corners", "overall"]},
             "openings": {"$profile": "dimensions.openings", "default": "jambs"},
             "preference": {"$profile": "dimensions.preference", "default": "faces"}}
_INTERIOR = {"preference": {"$profile": "dimensions.preference", "default": "faces"}}
_SHEETS = {"paper": {"$profile": "sheet.paper", "default": "A3"},
           "template": {"$profile": "sheet.template", "default": "full"},
           "elevations": {"$profile": "sheet.elevations", "default": False},
           "sections": {"$profile": "sheet.sections", "default": False}}


def _by_scope(step_id, command, params):
    """Two steps for one command: on every storey, or on the active one — whichever the «Onde» input says."""
    return [(step_id, command, dict(params), {"when": _ALL}),
            (step_id + "_piso", command, dict(params, storeys=_ACTIVE), {"when": _ONE})]


# key, (name pt, en), (about pt, en), category, inputs, steps
_FLOWS = (
    ("cotar_exterior", ("Cotar por fora", "Dimension outside"),
     ("As filas de cotas à volta do edifício, em cada planta: vãos, paredes interiores, cantos e total — as que o "
      "perfil de documentação pede. Correr outra vez refaz as mesmas cotas, não as duplica.",
      "The rows of dimensions round the building, on each plan: openings, inner walls, corners and overall — those "
      "the documentation profile asks for. Run again, the same dimensions are made again, not doubled."),
     "dimension", {"scope": _SCOPE},
     _by_scope("cotar", "doc.dimensions.exterior", _EXTERIOR)),
    ("cotar_interior", ("Cotar por dentro", "Dimension inside"),
     ("A largura e a profundidade de cada compartimento, de parede a parede, em cada planta.",
      "Each room's width and depth, from wall to wall, on each plan."),
     "dimension", {"scope": _SCOPE},
     _by_scope("cotar", "doc.dimensions.interior", _INTERIOR)),
    ("cotar_plantas", ("Cotar as plantas", "Dimension the plans"),
     ("As cotas por fora e, se o perfil as pedir, as cotas por dentro, em todos os pisos, num só passo.",
      "The outside dimensions and, when the profile asks for them, the inside ones, on every storey, in one step."),
     "dimension", {},
     [("fora", "doc.dimensions.exterior", _EXTERIOR),
      ("dentro", "doc.dimensions.interior", _INTERIOR,
       {"when": {"profile": "dimensions.interior", "op": "ne", "value": False}})]),
    ("tirar_cotas", ("Tirar as cotas automáticas", "Remove the automatic dimensions"),
     ("Tira das plantas as cotas postas pelas automações. As cotas desenhadas à mão ficam.",
      "Takes the dimensions the automations placed off the plans. Those drawn by hand stay."),
     "dimension", {"scope": _SCOPE},
     _by_scope("tirar", "doc.dimensions.clear", {})),
    ("numerar_vaos", ("Numerar portas e janelas", "Number doors and windows"),
     ("Numera de novo todas as portas (P1, P2…) e janelas (J1, J2…), piso a piso, pela ordem de leitura da planta.",
      "Numbers every door (P1, P2…) and window (J1, J2…) again, storey by storey, in the plan's reading order."),
     "annotation", {},
     [("numerar", "doc.openings.renumber", {})]),
    ("folhas_por_piso", ("Folhas por piso", "Sheets by storey"),
     ("Uma folha com a planta de cada piso, no papel e com o carimbo do perfil; se o perfil pedir, uma folha de "
      "alçados e uma de cortes. Uma folha que já existe com o mesmo nome não é feita outra vez.",
      "A sheet with each storey's plan, on the profile's paper and title block; when the profile asks, a sheet of "
      "elevations and one of sections. A sheet already there with the same name is not made again."),
     "sheets", {},
     [("folhas", "doc.sheets.by_storey", _SHEETS)]),
    ("verificar", ("Verificar o projeto", "Check the project"),
     ("Conta o que o modelo tem e corre o Verificador com as regras ativas no projeto. Não altera nada.",
      "Counts what the model has and runs the Verifier with the rules active in the project. It changes nothing."),
     "check", {},
     [("resumo", "doc.model.summary", {}),
      ("verificar", "doc.check.run", {})]),
    ("regularizar_gerar", ("Regularizar e gerar BIM", "Regularise and generate BIM"),
     ("A partir da Concepção: regulariza a planta e gera as paredes, as portas, as janelas e os ambientes. Precisa "
      "de compartimentos desenhados na aba Concepção.",
      "From the Concept: regularises the plan and generates the walls, doors, windows and rooms. It needs rooms "
      "drawn in the Concept tab."),
     "concept", {},
     [("regularizar", "concept.regularise", {}),
      ("gerar", "concept.generate", {})]),
    ("documentacao_base", ("Documentação base", "Basic documentation"),
     ("Numera as portas e janelas, cota as plantas por fora e (se o perfil pedir) por dentro, faz as folhas por piso "
      "e corre o Verificador — tudo num só passo de desfazer. É a primeira versão de «Gerar documentação do "
      "projeto»: ainda não faz cortes, mapas, etiquetas de vãos nem publica.",
      "Numbers the doors and windows, dimensions the plans outside and (when the profile asks) inside, makes the "
      "sheets by storey and runs the Verifier — all in one undo step. The first version of «Generate the project's "
      "documentation»: no sections, schedules, opening tags or publishing yet."),
     "flows", {},
     [("resumo", "doc.model.summary", {}),
      ("numerar", "doc.openings.renumber", {}, {"on_error": "skip"}),
      ("fora", "doc.dimensions.exterior", _EXTERIOR),
      ("dentro", "doc.dimensions.interior", _INTERIOR,
       {"when": {"profile": "dimensions.interior", "op": "ne", "value": False}}),
      ("folhas", "doc.sheets.by_storey", _SHEETS),
      ("verificar", "doc.check.run", {}, {"on_error": "skip"})]),
)


def _make(entry, lang):
    key, name, about, category, inputs, steps = entry
    k = 0 if lang == "pt" else 1
    made = []
    for item in steps:
        extra = copy.deepcopy(item[3]) if len(item) > 3 else {}
        made.append(flows.Step(id=item[0], command=item[1], params=copy.deepcopy(item[2]), **extra))
    shown = {}
    for name_in, prop in inputs.items():                # (the inputs' titles and labels, in the language asked)
        prop = dict(prop)
        if isinstance(prop.get("title"), tuple):
            prop["title"] = prop["title"][k]
        if isinstance(prop.get("labels"), dict):
            prop["labels"] = {v: (words[k] if isinstance(words, tuple) else words)
                              for v, words in prop["labels"].items()}
        shown[name_in] = prop
    return flows.Flow(name=name[k], steps=made, uid="native-" + key, description=about[k], category=category,
                      author="ArqSynth", inputs=shown, native=True, slug=key)


def all_flows(lang="pt"):
    """The program's own automations, in the order they are listed."""
    return [_make(entry, lang) for entry in _FLOWS]


def get(key, lang="pt"):
    return next((_make(entry, lang) for entry in _FLOWS if entry[0] == key), None)


def keys():
    return [entry[0] for entry in _FLOWS]
