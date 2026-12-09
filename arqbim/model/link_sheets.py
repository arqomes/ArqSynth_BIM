"""(0.667) The sheets of the linked blocks, seen from the set (docs/PLANO-VINCULO-DE-PROJETOS.md, step 2).

A block's sheets are the block's own: laid out, named and numbered in its file. The set only *shows* them — listed
in its navigator, opened to be looked at, printed and exported together with its own — each with the link's prefix
before its number (the owner's choice: «Prefixo por bloco» — A-01, A-02, B-01…). Nothing is written in the block's
file, and nothing of them is kept in the set's: they are read from the block as it was last read (project_links).

No Qt here. A page is what ui/pdf.write_sheets takes: (Sheet, [(drawing, Frame, label)], title block texts)."""

import os

from . import drawings, project_links
from . import sheets as sheets_model

COMPANY = sheets_model.PAGE_COMPANY    # in a page's texts: the company title block of the project the page is of

_MADE = {}                # file's key -> (the block's Document, {(kind, ref): Drawing or None}) — while it is that one


def brought(links):
    """[(link, block Document, [Sheet])] of the links that bring their sheets: read, with sheets, in the links'
    order. The same file linked twice (two links) comes twice, each with its own prefix."""
    out = []
    for link in links:
        if not link.wants("sheets"):
            continue
        block = project_links.document(link.path)
        if block is not None and block.sheets:
            out.append((link, block, list(block.sheets)))
    return out


def number_of(link, block, sheet):
    """A block's sheet's number in the set: the link's prefix, a dash, its number in the block ("A-01"); without a
    prefix, as in the block."""
    own = sheets_model.number_of(block.sheets, sheet, block.title_block)
    prefix = (link.prefix or "").strip()
    if not prefix:
        return own
    return "{}-{}".format(prefix, own) if own else prefix


def title_of(link, block, sheet):
    """«A-01 · Planta do piso 0»: a block's sheet as the set lists it."""
    return "{} · {}".format(number_of(link, block, sheet), sheet.name)


def listing(links):
    """For the navigator: ((link uid, the link's name, ((sheet uid, «A-01 · name»), …)), …) — hashable, so the tree is
    made again only when it changes."""
    return tuple((link.uid, link.name, tuple((s.uid, title_of(link, block, s)) for s in sheets))
                 for link, block, sheets in brought(links))


def find(links, link_uid, sheet_uid=None):
    """(link, block, sheet) of a link's uid and a sheet's — sheet None without `sheet_uid`; None when the link is
    gone, not read, does not bring its sheets, or the sheet is no longer in the block."""
    for link, block, sheets in brought(links):
        if link.uid != link_uid:
            continue
        if sheet_uid is None:
            return link, block, None
        sheet = next((s for s in sheets if s.uid == sheet_uid), None)
        return (link, block, sheet) if sheet is not None else None
    return None


def chosen(links, link_uid=None):
    """[(link, block, sheet)] with something on them (views or drawings from outside), of one link or of them all."""
    return [(link, block, s) for link, block, sheets in brought(links) if link_uid in (None, link.uid)
            for s in sheets if s.views or s.imports]


def set_names(doc):
    """(0.672) The sheet sets that can be published from the set: those of its own sheets and those of the blocks'
    sheets it brings (a block's sheets put in «Licenciamento» in its own file go with the set's «Licenciamento»), in
    alphabetical order."""
    names = {name for s in doc.sheets for name in s.sets}
    names |= {name for _link, _block, sheets in brought(getattr(doc, "project_links", ()))
              for s in sheets for name in s.sets}
    return sorted(names, key=str.lower)


def in_set(links, name):
    """(0.672) [(link, block, sheet)] of the blocks' sheets in the set `name` (as each block's file has it) with
    something on them, block by block, in the links' order."""
    return [(link, block, s) for link, block, s in chosen(links) if name in s.sets]


def project_of(link):
    """The block's project name when its title block has none: its file's."""
    return os.path.splitext(os.path.basename(link.path))[0]


def title_texts(link, block, sheet):
    """The texts of a block's sheet's title block: the block's own fields (its project, its client…), the sheet's
    name, and its number with the link's prefix. Its company title block goes with them (COMPANY): a page of the
    set's and one of a block's may be drawn by different ones."""
    texts = sheets_model.title_texts(block.title_block, sheet.name, number_of(link, block, sheet), project_of(link),
                                     sheet.revisions, len(block.sheets))
    texts[COMPANY] = block.title_block.get(sheets_model.COMPANY_KEY)
    return texts


def _kept(link, block):
    key = project_links.key_of(link.path)
    found = _MADE.get(key)
    if found is None or found[0] is not block:           # (read again: another Document — its drawings made again)
        found = _MADE[key] = (block, {})
    return found[1]


def missing(link, block, sheets):
    """The (kind, ref) of these sheets' views whose drawings are not made yet for the block as it was last read."""
    kept = _kept(link, block)
    out = []
    for sheet in sheets:
        for v in sheet.views:
            if (v.kind, v.ref) not in kept and (v.kind, v.ref) not in out:
                out.append((v.kind, v.ref))
    return out


def make(block, views):
    """{(kind, ref): Drawing or None} of a block's views, the block as it was last read (hidden lines: it takes a
    moment — the window runs it in its worker thread)."""
    return {(kind, ref): drawings.of_view(block, kind, ref, "") for kind, ref in views}


def keep(link, block, made):
    _kept(link, block).update(made)


def forget(path=None):
    """The drawings kept of a block's file (None: of every one) dropped."""
    if path is None:
        _MADE.clear()
    else:
        _MADE.pop(project_links.key_of(path), None)


def page(link, block, sheet, label_of=None):
    """A block's sheet as a page: (Sheet, [(drawing, Frame, label)], title block texts) — laid out as in the block
    (its views' scales, its own fields over the title block). The drawings must be made (missing / make / keep); a
    view whose drawing is not there is left out. label_of(block, kind, ref): a view's name under it."""
    kept = _kept(link, block)
    got = [kept.get((v.kind, v.ref)) for v in sheet.views]
    frames = sheets_model.layout(sheet, [sheets_model.extent(d) for d in got],
                                 [block.view_settings((v.kind, v.ref)).scale for v in sheet.views],
                                 len(block.title_block.get(sheets_model.EXTRA_KEY) or ()))
    placed = [(d, f, label_of(block, v.kind, v.ref) if label_of is not None else None)
              for d, f, v in zip(got, frames, sheet.views) if f is not None]
    return sheet, placed, title_texts(link, block, sheet)


def own_page(doc, page_):
    """A page of the set's own with its company title block beside its texts, to go in one file with the blocks'."""
    sheet, placed, texts = page_
    return sheet, placed, dict(texts, **{COMPANY: doc.title_block.get(sheets_model.COMPANY_KEY)})
