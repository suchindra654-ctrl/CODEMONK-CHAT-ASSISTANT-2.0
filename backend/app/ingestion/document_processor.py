
from pathlib import Path
from datetime import datetime
import re

import pymupdf  # PyMuPDF
from docx import Document


PROJECT_ROOT = Path(__file__).resolve().parents[3]

DOCUMENT_DIR = (
    PROJECT_ROOT
    / "data"
    / "source"
    / "VoltKart_Sample_Bundle"
    / "documents"
)

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def extract_document_units(file_path: Path):
    """Extract text while retaining page or section coordinates."""
    extension = file_path.suffix.lower()

    if extension == ".pdf":
        with pymupdf.open(file_path) as pdf:
            return [
                {
                    "text": page.get_text("text"),
                    "page": page_number,
                    "section": None,
                }
                for page_number, page in enumerate(pdf, start=1)
            ]

    if extension == ".docx":
        document = Document(file_path)
        has_headings = any(
            paragraph.text.strip()
            and paragraph.style
            and paragraph.style.name.startswith("Heading")
            for paragraph in document.paragraphs
        )
        units = []
        current_section = "Document body"
        paragraph_number = 0

        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue

            style_name = paragraph.style.name if paragraph.style else ""
            if style_name.startswith("Heading") or style_name == "Title":
                current_section = text
                units.append({"text": text, "section": current_section})
                continue

            paragraph_number += 1
            section = (
                current_section
                if has_headings
                else f"Paragraph {paragraph_number}"
            )
            units.append({"text": text, "section": section})

        for table_number, table in enumerate(document.tables, start=1):
            table_text = "\n".join(
                " | ".join(cell.text.strip() for cell in row.cells)
                for row in table.rows
            ).strip()
            if table_text:
                section = (
                    current_section
                    if has_headings
                    else f"Table {table_number}"
                )
                units.append({"text": table_text, "section": section})

        return units

    if extension == ".txt":
        content = file_path.read_text(
            encoding="utf-8",
            errors="replace"
        )
        units = []
        current_section = "Document body"
        paragraph_number = 0

        for block in re.split(r"\n\s*\n", content):
            block = block.strip()
            if not block:
                continue

            first_line = block.splitlines()[0].strip()
            heading = (
                first_line.startswith("#")
                or (
                    len(first_line) <= 100
                    and (
                        first_line.isupper()
                        or re.match(r"^\d+(?:\.\d+)*\s+\S+", first_line)
                    )
                )
            )
            if heading:
                current_section = first_line.lstrip("#").strip()
                units.append({
                    "text": block,
                    "section": current_section or "Document body",
                })
                continue

            paragraph_number += 1
            section = (
                f"{current_section} - Paragraph {paragraph_number}"
                if current_section != "Document body"
                else f"Paragraph {paragraph_number}"
            )
            units.append({
                "text": block,
                "section": section,
            })

        return units

    raise ValueError(f"Unsupported file type: {extension}")


def extract_text(file_path: Path) -> str:
    """Extract plain text from PDF, DOCX or TXT."""
    return "\n".join(
        unit["text"] for unit in extract_document_units(file_path)
    )


def identify_document_family(filename: str) -> str:
    """Group different versions of the same document."""

    name = filename.lower()

    if "return" in name and "policy" in name:
        return "return_policy"

    if "jd_ml_engineer" in name:
        return "ml_engineer_job_description"

    if "warranty" in name:
        return "warranty_terms"

    if "store_operations" in name:
        return "store_operations_notice"

    return "other"


def identify_document_version_family(filename: str) -> str:
    """Derive a stable version group for both known and generic filenames."""
    family = identify_document_family(filename)
    if family != "other":
        return family

    stem = Path(filename).stem.lower()
    stem = re.sub(
        r"(?<!\d)20\d{2}(?:[-_]\d{2}){0,2}(?!\d)",
        "",
        stem
    )
    stem = re.sub(
        r"(?:^|[_\W])(?:v|ver|version)[-_ ]?\d+(?:\.\d+)*(?=$|[_\W])",
        "",
        stem
    )
    stem = re.sub(
        r"(?:^|[_\W])(?:draft|final|latest|old|new)(?=$|[_\W])",
        "",
        stem
    )
    stem = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")
    return stem or "other"


def extract_document_date(filename: str, content: str):
    """Extract document date, preferring the date in the document."""

    patterns = [
        r"(?:Document Date|Effective Date)\s*:\s*"
        r"(\d{4}-\d{2}-\d{2})",
        r"(\d{4}-\d{2}-\d{2})"
    ]

    for pattern in patterns:
        match = re.search(pattern, content, re.IGNORECASE)

        if match:
            try:
                return datetime.strptime(
                    match.group(1), "%Y-%m-%d"
                ).date().isoformat()
            except ValueError:
                pass

    # Fallback to filename
    match = re.search(r"(\d{4}-\d{2}-\d{2})", filename)

    if match:
        try:
            return datetime.strptime(
                match.group(1), "%Y-%m-%d"
            ).date().isoformat()
        except ValueError:
            pass

    return None


def split_into_chunks(text: str, chunk_size=1000, overlap=150):
    """Split text into overlapping chunks."""

    if chunk_size <= 0 or overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "chunk_size must be positive and overlap must be smaller than chunk_size"
        )

    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        # Prefer ending at a paragraph or sentence boundary
        if end < len(text):
            boundary = max(
                text.rfind("\n", start, end),
                text.rfind(". ", start, end)
            )

            if boundary > start + chunk_size // 2:
                end = boundary + 1

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = max(end - overlap, start + 1)

    return chunks


def chunk_document_units(units, chunk_size=1000, overlap=150):
    chunks = []
    for unit in units:
        for text in split_into_chunks(unit["text"], chunk_size, overlap):
            chunks.append({
                "text": text,
                "page": unit.get("page"),
                "section": unit.get("section"),
            })
    return chunks


def process_documents():
    if not DOCUMENT_DIR.exists():
        raise FileNotFoundError(
            f"Document directory not found: {DOCUMENT_DIR}"
        )

    documents = []

    for file_path in sorted(DOCUMENT_DIR.iterdir()):
        if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        units = extract_document_units(file_path)
        content = "\n".join(unit["text"] for unit in units)

        if not content.strip():
            print(f"WARNING: No text extracted from {file_path.name}")
            continue

        family = identify_document_family(file_path.name)
        document_date = extract_document_date(
            file_path.name, content
        )

        chunks = chunk_document_units(units)

        for index, chunk in enumerate(chunks):
            documents.append({
                "text": chunk["text"],
                "metadata": {
                    "source": file_path.name,
                    "document_family": family,
                    "version_family": identify_document_version_family(
                        file_path.name
                    ),
                    "document_date": document_date,
                    "chunk_index": index,
                    "total_chunks": len(chunks),
                    "file_type": file_path.suffix.lower(),
                    "page": chunk["page"],
                    "section": chunk["section"],
                }
            })

        print(
            f"Processed: {file_path.name} | "
            f"Family: {family} | "
            f"Date: {document_date} | "
            f"Chunks: {len(chunks)}"
        )

    return documents
