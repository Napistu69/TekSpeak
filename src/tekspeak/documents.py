"""Open documents as plain text for reading aloud.

.txt / .md  : Python itself (UTF-8, UTF-16 or Windows-1252 text)
.pdf        : pypdf (BSD-3-Clause)
.docx       : python-docx (MIT)
.epub       : Python itself (zipfile + XML + HTML parser); no ebooklib, which is AGPL
"""
from __future__ import annotations

import posixpath
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

SUPPORTED = (".txt", ".md", ".markdown", ".pdf", ".docx", ".epub")
OPEN_FILTER = ("Documents (*.txt *.md *.markdown *.pdf *.docx *.epub);;Text (*.txt *.md *.markdown);;"
               "PDF (*.pdf);;Word (*.docx);;EPUB (*.epub);;All files (*)")
MAX_BYTES = 200 * 1024 * 1024


class DocumentError(Exception):
    """A document could not be read; the message is safe to show to the user."""


def decode_text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def tidy(text: str) -> str:
    """Normalise line endings and spaces, collapse runs of blank lines, keep paragraph breaks."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ").replace("\ufeff", "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    out: list[str] = []
    for ln in lines:
        if not ln and (not out or not out[-1]):
            continue
        out.append(ln)
    return "\n".join(out).strip()


# ---- Markdown ---------------------------------------------------------------------------------------------------
def markdown_to_text(md: str) -> str:
    md = md.replace("\r\n", "\n")
    md = re.sub(r"\A---\n.*?\n---\n", "", md, flags=re.S)                 # front matter
    md = re.sub(r"```.*?```|~~~.*?~~~", lambda m: "\n".join(
        m.group(0).split("\n")[1:-1]) + "\n", md, flags=re.S)             # code fences: keep the code lines
    md = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", md)                       # images -> alt text
    md = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", md)                        # links -> link text
    md = re.sub(r"<https?://[^>]+>", "", md)
    md = re.sub(r"^\s{0,3}#{1,6}\s+", "", md, flags=re.M)                  # headings
    md = re.sub(r"\s+#{1,6}\s*$", "", md, flags=re.M)
    md = re.sub(r"^\s{0,3}>\s?", "", md, flags=re.M)                       # quotes
    md = re.sub(r"^\s*([-*_])(\s*\1){2,}\s*$", "", md, flags=re.M)         # horizontal rules
    md = re.sub(r"^\s*[-*+]\s+(\[[ xX]\]\s+)?", "", md, flags=re.M)       # bullets / task lists
    md = re.sub(r"^\s*\d+[.)]\s+", "", md, flags=re.M)                     # numbered lists
    md = re.sub(r"^\s*\|?(\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$", "", md, flags=re.M)   # table rules
    md = re.sub(r"^\s*\|(.+)\|\s*$", lambda m: ", ".join(c.strip() for c in m.group(1).split("|") if c.strip()),
                md, flags=re.M)
    md = re.sub(r"(\*\*|__)(.+?)\1", r"\2", md)
    md = re.sub(r"(?<![\w*])(\*|_)(?!\s)(.+?)(?<!\s)\1(?![\w*])", r"\2", md)
    md = re.sub(r"~~(.+?)~~", r"\1", md)
    md = re.sub(r"`([^`]*)`", r"\1", md)
    md = re.sub(r"<[^>\n]+>", "", md)                                     # inline HTML
    return tidy(md)


# ---- HTML (EPUB chapters) ---------------------------------------------------------------------------------------
_BLOCK = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol", "tr", "table", "section",
          "article", "blockquote", "pre", "header", "footer", "hr", "dt", "dd", "figure", "figcaption", "title"}
_SKIP = {"script", "style", "noscript", "svg"}
_HEAD = {"head"}


class _HtmlText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0
        self._in_head = 0

    def handle_starttag(self, tag, attrs):
        if tag in _HEAD:
            self._in_head += 1
        elif tag in _SKIP:
            self._skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(", ")

    def handle_endtag(self, tag):
        if tag in _HEAD and self._in_head:
            self._in_head -= 1
        elif tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip and not self._in_head:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _HtmlText()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001 - broken HTML: keep what was parsed
        pass
    return tidy("".join(p.parts))


# ---- formats ----------------------------------------------------------------------------------------------------
def read_txt(path: Path) -> str:
    return tidy(decode_text(path.read_bytes()))


def read_md(path: Path) -> str:
    return markdown_to_text(decode_text(path.read_bytes()))


def read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover
        raise DocumentError("PDF support is missing (pypdf is not installed).") from exc
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001
                raise DocumentError("This PDF is password-protected.") from exc
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:  # noqa: BLE001 - skip a damaged page, keep the rest
                continue
    except DocumentError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DocumentError(f"Could not read this PDF: {exc}") from exc
    text = tidy("\n\n".join(pages))
    if not text:
        raise DocumentError("No text found in this PDF. Scanned PDFs (pictures of pages) cannot be read aloud.")
    return text


def read_docx(path: Path) -> str:
    try:
        import docx
    except ImportError as exc:  # pragma: no cover
        raise DocumentError("Word support is missing (python-docx is not installed).") from exc
    try:
        d = docx.Document(str(path))
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        parts: list[str] = []
        for block in d.iter_inner_content():
            if isinstance(block, Paragraph):
                parts.append(block.text)
            elif isinstance(block, Table):
                for row in block.rows:
                    cells: list[str] = []
                    for c in row.cells:
                        t = c.text.strip()
                        if t and t not in cells:
                            cells.append(t)
                    parts.append(", ".join(cells))
    except Exception as exc:  # noqa: BLE001
        raise DocumentError(f"Could not read this Word document: {exc}") from exc
    return tidy("\n".join(parts))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def read_epub(path: Path) -> str:
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise DocumentError("This EPUB file is damaged or not an EPUB.") from exc
    with zf:
        names = set(zf.namelist())
        opf_path = None
        if "META-INF/container.xml" in names:
            try:
                root = ElementTree.fromstring(zf.read("META-INF/container.xml"))
                for el in root.iter():
                    if _local(el.tag) == "rootfile" and el.get("full-path"):
                        opf_path = el.get("full-path")
                        break
            except ElementTree.ParseError:
                opf_path = None
        if opf_path is None or opf_path not in names:
            opf_path = next((n for n in sorted(names) if n.lower().endswith(".opf")), None)
        order: list[str] = []
        if opf_path:
            base = posixpath.dirname(opf_path)
            try:
                opf = ElementTree.fromstring(zf.read(opf_path))
                manifest, spine = {}, []
                for el in opf.iter():
                    if _local(el.tag) == "item" and el.get("id") and el.get("href"):
                        manifest[el.get("id")] = el.get("href")
                    elif _local(el.tag) == "itemref" and el.get("idref"):
                        spine.append(el.get("idref"))
                for idref in spine:
                    href = manifest.get(idref)
                    if href:
                        full = posixpath.normpath(posixpath.join(base, unquote(href.split("#")[0])))
                        if full in names:
                            order.append(full)
            except ElementTree.ParseError:
                pass
        if not order:
            order = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))
        chapters = []
        for name in order:
            if name.lower().endswith((".xhtml", ".html", ".htm")):
                chapters.append(html_to_text(decode_text(zf.read(name))))
    text = tidy("\n\n".join(c for c in chapters if c))
    if not text:
        raise DocumentError("No readable text found in this EPUB.")
    return text


def load_document(path: str | Path) -> str:
    p = Path(path)
    if not p.is_file():
        raise DocumentError(f"File not found: {p}")
    if p.stat().st_size > MAX_BYTES:
        raise DocumentError("This file is too large to open (over 200 MB).")
    ext = p.suffix.lower()
    if ext == ".txt":
        return read_txt(p)
    if ext in (".md", ".markdown"):
        return read_md(p)
    if ext == ".pdf":
        return read_pdf(p)
    if ext == ".docx":
        return read_docx(p)
    if ext == ".epub":
        return read_epub(p)
    if ext == ".doc":
        raise DocumentError("Old .doc files are not supported. Save it as .docx first.")
    data = p.read_bytes()
    if b"\x00" in data[:4096]:
        raise DocumentError(f"TekSpeak cannot open {ext or 'this kind of'} files. "
                            "Supported: .txt, .md, .pdf, .docx, .epub.")
    return tidy(decode_text(data))
