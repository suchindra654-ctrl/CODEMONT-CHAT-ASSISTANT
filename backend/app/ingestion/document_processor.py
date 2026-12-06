
from pathlib import Path
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from docx import Document as DocxDocument


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def extract_document_text(file_bytes: bytes, filename: str):
    """
    Extract text from PDF, DOCX and TXT files.

    Returns:
        List of sections:
        [
            {
                "text": "...",
                "page_number": 1 or None
            }
        ]
    """

    if not isinstance(file_bytes, bytes) or not file_bytes:
        raise ValueError("Document file is empty or invalid.")

    extension = Path(filename or "").suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            "Unsupported document format. Upload PDF, DOCX or TXT files."
        )

    sections = []

    # PDF extraction
    if extension == ".pdf":
        try:
            reader = PdfReader(BytesIO(file_bytes))

            if reader.is_encrypted:
                raise ValueError(
                    "Encrypted PDFs are not supported."
                )

            for page_number, page in enumerate(reader.pages, start=1):
                page_text = page.extract_text() or ""

                if page_text.strip():
                    sections.append({
                        "text": page_text.strip(),
                        "page_number": page_number
                    })

        except ValueError:
            raise
        except (PdfReadError, OSError, Exception) as exc:
            raise ValueError(
                f"Unable to extract text from PDF: {exc}"
            )

    # DOCX extraction
    elif extension == ".docx":
        try:
            document = DocxDocument(BytesIO(file_bytes))

            content = []

            # Extract paragraphs.
            for paragraph in document.paragraphs:
                paragraph_text = paragraph.text.strip()

                if paragraph_text:
                    content.append(paragraph_text)

            # Extract table contents.
            for table in document.tables:
                for row in table.rows:
                    cells = [
                        cell.text.strip().replace("\n", " ")
                        for cell in row.cells
                    ]

                    if any(cells):
                        content.append(" | ".join(cells))

            extracted_text = "\n".join(content).strip()

            if extracted_text:
                sections.append({
                    "text": extracted_text,
                    "page_number": None
                })

        except Exception as exc:
            raise ValueError(
                f"Unable to extract text from DOCX: {exc}"
            )

    # TXT extraction
    elif extension == ".txt":
        try:
            extracted_text = file_bytes.decode("utf-8-sig")

        except UnicodeDecodeError:
            raise ValueError(
                "TXT file must use UTF-8 encoding."
            )

        if extracted_text.strip():
            sections.append({
                "text": extracted_text.strip(),
                "page_number": None
            })

    if not sections:
        raise ValueError(
            "No readable text was found in the document."
        )

    return sections
