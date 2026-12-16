""".docx in and out, standard library only.

render(): a CV written in a small Markdown subset -> ATS-safe .docx (single column, no tables/images/text boxes).
  Supported: '# Name', '## Section', '### Role/Project line', '- bullet', plain paragraphs, **bold** inline,
  [text](url) links (rendered as plain text). Export to PDF from Word/LibreOffice if a portal wants PDF.
extract_text(): a .docx CV -> plain text (paragraph order preserved), so DOCX CVs can be read without extra packages.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

FONT = "Calibri"
CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""
RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""
CORE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>{title}</dc:title><dc:creator>{author}</dc:creator></cp:coreProperties>"""


def _runs(text: str, size: int, bold_all: bool = False) -> str:
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)
    out = []
    for i, part in enumerate(re.split(r"\*\*", text)):
        if not part:
            continue
        bold = bold_all or i % 2 == 1
        props = f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>{"<w:b/>" if bold else ""}<w:sz w:val="{size}"/>'
        out.append(f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def _p(runs: str, before=0, after=60, indent="", border=False, align="") -> str:
    ppr = f'<w:spacing w:before="{before}" w:after="{after}"/>'
    if indent:
        ppr += indent
    if border:
        ppr += '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="000000"/></w:pBdr>'
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    return f"<w:p><w:pPr>{ppr}</w:pPr>{runs}</w:p>"


def markdown_to_document_xml(md: str) -> str:
    body = []
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)  # authoring notes never reach the document
    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip() == "---":
            continue
        if line.startswith("# "):
            body.append(_p(_runs(line[2:], 32, True), after=40))
        elif line.startswith("## "):
            body.append(_p(_runs(line[3:].upper(), 23, True), before=160, after=60, border=True))
        elif line.startswith("### "):
            body.append(_p(_runs(line[4:], 21, True), before=80, after=20))
        elif re.match(r"^\s*[-*] ", line):
            body.append(_p(_runs("• " + re.sub(r"^\s*[-*] ", "", line), 20), after=20,
                           indent='<w:ind w:left="300" w:hanging="200"/>'))
        else:
            body.append(_p(_runs(line, 20), after=40))
    sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="850" w:right="850" w:bottom="850" w:left="850" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            + "".join(body) + sect + "</w:body></w:document>")


def render(md_path: Path, out_path: Path | None = None) -> Path:
    md = md_path.read_text(encoding="utf-8")
    out_path = out_path or md_path.with_suffix(".docx")
    name = next((l[2:].strip() for l in md.splitlines() if l.startswith("# ")), "CV")
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CT)
        z.writestr("_rels/.rels", RELS)
        z.writestr("docProps/core.xml", CORE.format(title=escape(f"{name} - CV"), author=escape(name)))
        z.writestr("word/document.xml", markdown_to_document_xml(md))
    return out_path


def extract_text(docx_path: Path) -> str:
    """Plain text of a .docx: one line per paragraph, tabs between table cells."""
    with zipfile.ZipFile(docx_path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    xml = re.sub(r"<w:tab/>", "<w:t>\t</w:t>", xml)
    xml = re.sub(r"<w:br[^>]*/>", "<w:t>\n</w:t>", xml)
    xml = re.sub(r"</w:tc>", "<w:t>\t</w:t></w:tc>", xml)
    lines = []
    for para in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        text = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", para, re.S))
        lines.append(text)
    from xml.sax.saxutils import unescape
    return "\n".join(unescape(l, {"&quot;": '"', "&apos;": "'"}) for l in lines if l.strip())
