import pytest

from fixtures import make_all
from tekspeak.documents import DocumentError, load_document, markdown_to_text


@pytest.fixture
def docs(tmp_path):
    return make_all(tmp_path / "docs")


def test_txt(docs):
    assert load_document(docs["txt"]) == "Plain text line one.\n\nSecond paragraph here."


def test_txt_utf16(docs):
    assert load_document(docs["txt16"]) == "UTF sixteen text."


def test_markdown(docs):
    t = load_document(docs["md"])
    assert t.startswith("Heading One")
    assert "Some bold and italic text with a link." in t
    assert "bullet one" in t and "done task" in t and "quoted line" in t
    assert "a, b" in t and "1, 2" in t and "---" not in t
    assert "code line" in t and "```" not in t and "title: x" not in t
    assert "*" not in t and "https" not in t


def test_pdf(docs):
    t = load_document(docs["pdf"])
    assert "First PDF sentence." in t and "Second PDF sentence." in t


def test_docx(docs):
    t = load_document(docs["docx"])
    assert "Docx Title" in t and "A Word paragraph." in t and "Cell A, Cell B" in t


def test_epub_spine_order_and_clean(docs):
    t = load_document(docs["epub"])
    assert t.index("Chapter One") < t.index("Second chapter text.")
    assert "First chapter text & more." in t
    assert "hidden title" not in t and "bad()" not in t and "<" not in t


def test_epub_without_container(tmp_path):
    import zipfile
    p = tmp_path / "loose.epub"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("a/page.xhtml", "<html><body><p>Loose page.</p></body></html>")
    assert load_document(p) == "Loose page."


def test_errors(tmp_path):
    with pytest.raises(DocumentError):
        load_document(tmp_path / "missing.txt")
    bad = tmp_path / "bad.epub"
    bad.write_bytes(b"not a zip")
    with pytest.raises(DocumentError):
        load_document(bad)
    old = tmp_path / "old.doc"
    old.write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(DocumentError):
        load_document(old)
    binary = tmp_path / "x.bin"
    binary.write_bytes(b"\x00\x01\x02\x00")
    with pytest.raises(DocumentError):
        load_document(binary)


def test_markdown_helpers():
    assert markdown_to_text("snake_case_name stays") == "snake_case_name stays"
