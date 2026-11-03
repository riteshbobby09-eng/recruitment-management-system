import io
from pathlib import Path

import pymupdf
from docx import Document
from docx.table import Table

SUPPORTED_EXTENSIONS = (".pdf", ".docx")


class ExtractionError(ValueError):
    pass


def extract_text(data: bytes, filename: str) -> str:
    extension = Path(filename).suffix.lower()
    if extension == ".pdf":
        text = _extract_pdf(data, filename)
    elif extension == ".docx":
        text = _extract_docx(data, filename)
    else:
        raise ExtractionError(f"{filename}: only PDF and DOCX files are supported.")

    if not text.strip():
        raise ExtractionError(
            f"{filename}: no text found. Scanned (image-only) PDFs need OCR, which is not supported yet."
        )
    return text


def _extract_pdf(data: bytes, filename: str) -> str:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            return "\n".join(page.get_text() for page in document)
    except Exception as exc:
        raise ExtractionError(f"{filename}: could not read PDF ({exc}).") from exc


def _extract_docx(data: bytes, filename: str) -> str:
    try:
        document = Document(io.BytesIO(data))
    except Exception as exc:
        raise ExtractionError(f"{filename}: could not read DOCX ({exc}).") from exc

    lines = []
    # Body order matters: section detection depends on headings preceding their content.
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                previous = None
                for cell in row.cells:
                    text = cell.text.strip()
                    # Merged cells repeat the same text across the row.
                    if text and text != previous:
                        lines.append(text)
                    previous = text
        elif block.text.strip():
            lines.append(block.text)
    return "\n".join(lines)
