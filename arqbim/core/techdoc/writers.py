"""(0.701) DocumentationExportEngine's editable files (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §9): a written document
(core/techdoc/documents, as kept) as a Word document (.docx, Office Open XML) and as an OpenDocument text (.odt) —
both written here with the standard library (zipfile + XML), with no new package. Headings use the word processor's
own heading styles, so the file opens with a navigable outline and can be restyled; tables are real tables.

The PDF and the HTML page come from documents.html (the PDF through ui/report_pdf, Qt's)."""

import zipfile
from xml.sax.saxutils import escape

# ---------------------------------------------------------------- DOCX

_CT = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
       '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
       '<Default Extension="xml" ContentType="application/xml"/>'
       '<Override PartName="/word/document.xml" '
       'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
       '<Override PartName="/word/styles.xml" '
       'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
       '<Override PartName="/docProps/core.xml" '
       'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
       '</Types>')
_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
         'officeDocument" Target="word/document.xml"/>'
         '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/'
         'core-properties" Target="docProps/core.xml"/></Relationships>')
_DOC_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
             'styles" Target="styles.xml"/></Relationships>')
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _style(sid, name, size, bold=False, based="Normal", outline=None, color=None, italic=False):
    rpr = "<w:sz w:val='{}'/>".format(size) + ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + \
        ("<w:color w:val='{}'/>".format(color) if color else "")
    ppr = "<w:outlineLvl w:val='{}'/>".format(outline) if outline is not None else ""
    return ("<w:style w:type='paragraph' w:styleId='{0}'><w:name w:val='{1}'/>{2}<w:qFormat/>"
            "<w:pPr><w:spacing w:before='{3}' w:after='80'/>{4}</w:pPr><w:rPr>{5}</w:rPr></w:style>").format(
        sid, name, "<w:basedOn w:val='{}'/>".format(based) if based else "", 240 if outline is not None else 0,
        ppr, rpr)


_STYLES = ("<?xml version='1.0' encoding='UTF-8' standalone='yes'?><w:styles xmlns:w='{}'>"
           "<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii='Arial' w:hAnsi='Arial' w:cs='Arial'/>"
           "<w:sz w:val='21'/><w:lang w:val='pt-PT'/></w:rPr></w:rPrDefault></w:docDefaults>".format(_W)
           + _style("Normal", "Normal", 21, based=None)
           + _style("Title", "Title", 32, True, outline=0)
           + _style("Heading1", "heading 1", 24, True, outline=0)
           + _style("Heading2", "heading 2", 21, True, outline=1)
           + _style("Manual", "Texto do projetista", 21, color="0B3D91")
           + _style("Prompt", "Por escrever", 21, color="AA3333", italic=True)
           + _style("ListParagraph", "List Paragraph", 21)
           + "<w:style w:type='table' w:styleId='TableGrid'><w:name w:val='Table Grid'/><w:tblPr><w:tblBorders>"
           + "".join("<w:{} w:val='single' w:sz='4' w:color='888888'/>".format(s)
                     for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
           + "</w:tblBorders></w:tblPr></w:style></w:styles>")


def _p(text, style=None):
    ppr = "<w:pPr><w:pStyle w:val='{}'/></w:pPr>".format(style) if style else ""
    return "<w:p>{}<w:r><w:t xml:space='preserve'>{}</w:t></w:r></w:p>".format(ppr, escape(text or ""))


def _table(rows):
    if not rows:
        return ""
    out = ["<w:tbl><w:tblPr><w:tblStyle w:val='TableGrid'/><w:tblW w:w='0' w:type='auto'/></w:tblPr>"]
    for k, row in enumerate(rows):
        cells = "".join("<w:tc><w:p><w:r>{}<w:t xml:space='preserve'>{}</w:t></w:r></w:p></w:tc>".format(
            "<w:rPr><w:b/></w:rPr>" if k == 0 else "", escape(str(c))) for c in row)
        out.append("<w:tr>{}</w:tr>".format(cells))
    out.append("</w:tbl>")
    return "".join(out) + _p("")


def _core(title):
    return ("<?xml version='1.0' encoding='UTF-8' standalone='yes'?>"
            "<cp:coreProperties xmlns:cp='http://schemas.openxmlformats.org/package/2006/metadata/core-properties' "
            "xmlns:dc='http://purl.org/dc/elements/1.1/'><dc:title>{}</dc:title><dc:creator>ArqSynth BIM"
            "</dc:creator></cp:coreProperties>").format(escape(title or ""))


def write_docx(path, doc_dict, project=""):
    """The document as a .docx: Title, then each heading as «Heading 1», each paragraph — what the designer wrote
    in its own style («Texto do projetista»), a section to write in «Por escrever» —, lists and tables."""
    body = [_p(doc_dict.get("title", ""), "Title")]
    if project:
        body.append(_p(project))
    for b in doc_dict.get("blocks") or ():
        kind = b.get("kind")
        if kind == "heading":
            body.append(_p(b.get("text"), "Heading1"))
        elif kind == "subheading":                      # (0.706) an article of the specification book
            body.append(_p(b.get("text"), "Heading2"))
        elif kind == "paragraph":
            style = {"manual": "Manual", "prompt": "Prompt"}.get(b.get("origin"))
            body.append(_p(b.get("text"), style))
        elif kind == "list":
            body += [_p("• " + i, "ListParagraph") for i in b.get("rows") or ()]
        elif kind == "table":
            body.append(_table(b.get("rows") or ()))
    document = ("<?xml version='1.0' encoding='UTF-8' standalone='yes'?><w:document xmlns:w='{}'><w:body>{}"
                "<w:sectPr><w:pgSz w:w='11906' w:h='16838'/><w:pgMar w:top='1134' w:right='1134' w:bottom='1134' "
                "w:left='1418' w:header='709' w:footer='709' w:gutter='0'/></w:sectPr></w:body></w:document>").format(
        _W, "".join(body))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/_rels/document.xml.rels", _DOC_RELS)
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", _STYLES)
        z.writestr("docProps/core.xml", _core(doc_dict.get("title")))


# ---------------------------------------------------------------- ODT

_ODT_NS = ("xmlns:office='urn:oasis:names:tc:opendocument:xmlns:office:1.0' "
           "xmlns:style='urn:oasis:names:tc:opendocument:xmlns:style:1.0' "
           "xmlns:text='urn:oasis:names:tc:opendocument:xmlns:text:1.0' "
           "xmlns:table='urn:oasis:names:tc:opendocument:xmlns:table:1.0' "
           "xmlns:fo='urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0' office:version='1.2'")
_MANIFEST = ("<?xml version='1.0' encoding='UTF-8'?><manifest:manifest "
             "xmlns:manifest='urn:oasis:names:tc:opendocument:xmlns:manifest:1.0' manifest:version='1.2'>"
             "<manifest:file-entry manifest:full-path='/' manifest:version='1.2' "
             "manifest:media-type='application/vnd.oasis.opendocument.text'/>"
             "<manifest:file-entry manifest:full-path='content.xml' manifest:media-type='text/xml'/>"
             "<manifest:file-entry manifest:full-path='styles.xml' manifest:media-type='text/xml'/>"
             "</manifest:manifest>")
_ODT_STYLES = ("<?xml version='1.0' encoding='UTF-8'?><office:document-styles {}><office:styles>"
               "<style:style style:name='Standard' style:family='paragraph'><style:text-properties "
               "style:font-name='Arial' fo:font-size='10.5pt'/></style:style>"
               "<style:style style:name='Title' style:family='paragraph' style:parent-style-name='Standard'>"
               "<style:text-properties fo:font-size='16pt' fo:font-weight='bold'/></style:style>"
               "<style:style style:name='Heading_20_1' style:display-name='Heading 1' style:family='paragraph' "
               "style:parent-style-name='Standard' style:default-outline-level='1'><style:paragraph-properties "
               "fo:margin-top='0.4cm' fo:margin-bottom='0.1cm'/><style:text-properties fo:font-size='12pt' "
               "fo:font-weight='bold'/></style:style>"
               "<style:style style:name='Heading_20_2' style:display-name='Heading 2' style:family='paragraph' "
               "style:parent-style-name='Standard' style:default-outline-level='2'><style:paragraph-properties "
               "fo:margin-top='0.3cm' fo:margin-bottom='0.1cm'/><style:text-properties fo:font-size='10.5pt' "
               "fo:font-weight='bold'/></style:style>"
               "<style:style style:name='Manual' style:display-name='Texto do projetista' style:family='paragraph' "
               "style:parent-style-name='Standard'><style:text-properties fo:color='#0b3d91'/></style:style>"
               "<style:style style:name='Prompt' style:display-name='Por escrever' style:family='paragraph' "
               "style:parent-style-name='Standard'><style:text-properties fo:color='#aa3333' "
               "fo:font-style='italic'/></style:style>"
               "</office:styles></office:document-styles>").format(_ODT_NS)


def write_odt(path, doc_dict, project=""):
    """The document as an OpenDocument text, with the same styles as the .docx."""
    body = ["<text:p text:style-name='Title'>{}</text:p>".format(escape(doc_dict.get("title", "")))]
    if project:
        body.append("<text:p>{}</text:p>".format(escape(project)))
    for b in doc_dict.get("blocks") or ():
        kind = b.get("kind")
        if kind == "heading":
            body.append("<text:h text:style-name='Heading_20_1' text:outline-level='1'>{}</text:h>".format(
                escape(b.get("text") or "")))
        elif kind == "subheading":
            body.append("<text:h text:style-name='Heading_20_2' text:outline-level='2'>{}</text:h>".format(
                escape(b.get("text") or "")))
        elif kind == "paragraph":
            style = {"manual": "Manual", "prompt": "Prompt"}.get(b.get("origin"), "Standard")
            body.append("<text:p text:style-name='{}'>{}</text:p>".format(style, escape(b.get("text") or "")))
        elif kind == "list":
            body.append("<text:list>" + "".join("<text:list-item><text:p>{}</text:p></text:list-item>".format(
                escape(i)) for i in b.get("rows") or ()) + "</text:list>")
        elif kind == "table":
            rows = b.get("rows") or ()
            if rows:
                body.append("<table:table><table:table-column table:number-columns-repeated='{}'/>".format(
                    len(rows[0])) + "".join(
                    "<table:table-row>" + "".join("<table:table-cell><text:p>{}</text:p></table:table-cell>".format(
                        escape(str(c))) for c in r) + "</table:table-row>" for r in rows) + "</table:table>")
    content = ("<?xml version='1.0' encoding='UTF-8'?><office:document-content {}><office:body><office:text>{}"
               "</office:text></office:body></office:document-content>").format(_ODT_NS, "".join(body))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.text",
                   compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/manifest.xml", _MANIFEST, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("content.xml", content, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("styles.xml", _ODT_STYLES, compress_type=zipfile.ZIP_DEFLATED)
