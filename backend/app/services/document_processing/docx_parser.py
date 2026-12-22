"""DOCX has no stable rendered pagination. Count explicit Word page breaks."""

from pathlib import Path

from docx import Document as WordDocument
from docx.oxml.ns import qn


def read_docx(path: Path) -> list[str]:
    document = WordDocument(path)
    pages: list[list[str]] = [[]]
    # Body paragraphs include table cells in source order, excluding header/footer parts.
    for paragraph in document.element.body.iter(qn("w:p")):
        style = paragraph.find("w:pPr/w:pStyle", paragraph.nsmap)
        if style is not None and style.get(qn("w:val"), "").startswith("Heading"):
            pages[-1].append("## ")
        for node in paragraph.iter():
            if node.tag == qn("w:t"):
                pages[-1].append(node.text or "")
            elif node.tag == qn("w:tab"):
                pages[-1].append(" ")
            elif node.tag == qn("w:br"):
                if node.get(qn("w:type")) == "page":
                    pages.append([])
                else:
                    pages[-1].append("\n")
        pages[-1].append("\n")
    return ["".join(lines) for lines in pages]
