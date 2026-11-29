"""Read uploaded resumes / job descriptions (PDF, DOCX, TXT) into clean text.

Bad files raise InvalidDocument with a message that is safe to show to the user.
"""
import io
import re
import unicodedata
from pathlib import Path

import pymupdf as fitz  # PyMuPDF
from docx import Document

MAX_BYTES = 5 * 1024 * 1024  # 5 MB
MIN_CHARS = 200              # less than this = probably a scanned image or an empty file
SUPPORTED = {".pdf", ".docx", ".txt"}


class InvalidDocument(ValueError):
    """A file we cannot use. The message is written for the end user."""


def read_pdf(data: bytes) -> str:
    try:
        document = fitz.open(stream=data, filetype="pdf")
    except Exception as error:
        raise InvalidDocument("This PDF could not be opened. It may be damaged.") from error
    if document.needs_pass:
        raise InvalidDocument("This PDF is password-protected. Please upload an unlocked copy.")
    pages = [page.get_text("text", sort=True) for page in document]  # sort=True keeps reading order
    document.close()
    return "\n".join(pages)


def read_docx(data: bytes) -> str:
    try:
        document = Document(io.BytesIO(data))
    except Exception as error:
        raise InvalidDocument("This Word file could not be opened. Please save it as .docx or PDF.") from error
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:  # many CV templates put content in tables
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def read_txt(data: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise InvalidDocument("This text file uses an unsupported encoding.")


def clean_text(text: str) -> str:
    """Normalise characters, bullets and whitespace without removing content."""
    text = unicodedata.normalize("NFKC", text).replace("\x00", "")
    text = re.sub(r"[•●▪◦■►✓✔➢➤\uf0b7\uf0a7]", "-", text)  # bullet symbols -> '-'
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def read_document(filename: str, data: bytes) -> str:
    """Validate and read one uploaded file. Returns clean text or raises InvalidDocument."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise InvalidDocument(f"Unsupported file type '{suffix or 'none'}'. Please upload PDF, DOCX or TXT.")
    if not data:
        raise InvalidDocument("The file is empty.")
    if len(data) > MAX_BYTES:
        raise InvalidDocument("The file is larger than 5 MB.")

    reader = {".pdf": read_pdf, ".docx": read_docx, ".txt": read_txt}[suffix]
    text = clean_text(reader(data))
    if len(text) < MIN_CHARS:
        raise InvalidDocument("Almost no readable text was found. Scanned (image-only) documents are not supported.")
    return text