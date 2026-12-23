"""Generated sample documents for the importer tests."""
from __future__ import annotations

import zipfile
from pathlib import Path


def tiny_pdf(text_lines: list[str]) -> bytes:
    parts = ["BT /F1 18 Tf 72 720 Td 22 TL"]
    for ln in text_lines:
        esc = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        parts.append(f"({esc}) '")
    parts.append("ET")
    stream = "\n".join(parts).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def make_all(folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    f = {}
    f["txt"] = folder / "notes.txt"
    f["txt"].write_text("Plain text line one.\r\n\r\n\r\nSecond paragraph here.\r\n", encoding="utf-8")
    f["txt16"] = folder / "utf16.txt"
    f["txt16"].write_text("UTF sixteen text.", encoding="utf-16")
    f["md"] = folder / "readme.md"
    f["md"].write_text("---\ntitle: x\n---\n# Heading One\n\nSome **bold** and *italic* text with a [link](https://x.y).\n\n"
                      "- bullet one\n- [x] done task\n\n> quoted line\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n"
                      "```\ncode line\n```\n", encoding="utf-8")
    f["pdf"] = folder / "doc.pdf"
    f["pdf"].write_bytes(tiny_pdf(["First PDF sentence.", "Second PDF sentence."]))
    import docx
    d = docx.Document()
    d.add_heading("Docx Title", 1)
    d.add_paragraph("A Word paragraph.")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text = "Cell A"
    t.rows[0].cells[1].text = "Cell B"
    f["docx"] = folder / "doc.docx"
    d.save(str(f["docx"]))
    f["epub"] = folder / "book.epub"
    with zipfile.ZipFile(f["epub"], "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?><container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                   '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                   '</rootfiles></container>')
        z.writestr("OEBPS/content.opf",
                   '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
                   '<manifest><item id="c2" href="chap2.xhtml" media-type="application/xhtml+xml"/>'
                   '<item id="c1" href="chap1.xhtml" media-type="application/xhtml+xml"/></manifest>'
                   '<spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>')
        z.writestr("OEBPS/chap1.xhtml", "<html><head><title>hidden title</title><style>p{}</style></head>"
                                      "<body><h1>Chapter One</h1><p>First chapter text &amp; more.</p></body></html>")
        z.writestr("OEBPS/chap2.xhtml", "<html><body><p>Second chapter text.</p><script>bad()</script></body></html>")
    return f
