"""Tests for reading PDF/DOCX files and redacting contact details."""
import io
import sys
from pathlib import Path

import pymupdf as fitz
import pytest
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.ingestion.pii import redact_contacts
from hyrion.ingestion.readers import InvalidDocument, read_document

RESUME = ("QA Engineer at Example Ltd, 2019 - 2022. Built test automation with Selenium WebDriver and Java. "
          "Wrote SQL queries for data validation. B.Sc. in Computer Science, 2018. "
          "Contact: jane.doe@example.com, +880 1712-345678, linkedin.com/in/janedoe")


def make_pdf(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 550, 800), text, fontsize=11)
    return document.tobytes()


def make_docx(text: str, table_cell: str = "") -> bytes:
    document = Document()
    document.add_paragraph(text)
    if table_cell:
        document.add_table(rows=1, cols=1).rows[0].cells[0].text = table_cell
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_reads_pdf():
    assert "Selenium" in read_document("cv.pdf", make_pdf(RESUME))


def test_reads_docx_including_tables():
    text = read_document("cv.docx", make_docx(RESUME, table_cell="Skills: Kubernetes"))
    assert "Selenium" in text and "Kubernetes" in text


@pytest.mark.parametrize("name, data", [
    ("cv.exe", b"abc"),            # unsupported type
    ("cv.pdf", b""),               # empty
    ("cv.pdf", b"not a real pdf"), # corrupted
    ("cv.pdf", make_pdf("Hi")),    # almost no text (like a scanned image)
])
def test_bad_files_are_rejected(name, data):
    with pytest.raises(InvalidDocument):
        read_document(name, data)


def test_contacts_removed_but_years_kept():
    text, counts = redact_contacts(RESUME)
    assert "jane.doe@example.com" not in text and "1712" not in text and "linkedin" not in text
    assert "2019 - 2022" in text and "2018" in text
    assert counts == {"emails": 1, "links": 1, "phones": 1}