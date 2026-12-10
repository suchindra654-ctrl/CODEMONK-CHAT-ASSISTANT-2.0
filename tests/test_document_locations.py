import pymupdf
from docx import Document

from app.ingestion.document_processor import (
    extract_document_units,
    identify_document_version_family,
)


def test_pdf_text_retains_page_numbers(tmp_path):
    path = tmp_path / "policy.pdf"
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "First page")
    document.new_page().insert_text((72, 72), "Second page")
    document.save(path)
    document.close()

    units = extract_document_units(path)

    assert [(unit["text"].strip(), unit["page"]) for unit in units] == [
        ("First page", 1),
        ("Second page", 2),
    ]


def test_docx_and_text_retain_section_references(tmp_path):
    docx_path = tmp_path / "policy.docx"
    document = Document()
    document.add_heading("Returns", level=1)
    document.add_paragraph("Return conditions apply.")
    document.add_heading("Refunds", level=1)
    document.add_paragraph("Refunds are processed after inspection.")
    document.save(docx_path)

    docx_units = extract_document_units(docx_path)
    assert any(unit["section"] == "Returns" for unit in docx_units)
    assert any(unit["section"] == "Refunds" for unit in docx_units)

    text_path = tmp_path / "policy.txt"
    text_path.write_text(
        "# Return terms\n\nItems must be unused.\n\n## Refunds\n\n"
        "Refunds take five days.",
        encoding="utf-8"
    )
    text_units = extract_document_units(text_path)

    assert any(unit["section"] == "Return terms" for unit in text_units)
    assert any(unit["section"] == "Refunds" for unit in text_units)


def test_generic_filename_versions_share_a_version_family():
    assert identify_document_version_family("handbook_v1.pdf") == "handbook"
    assert identify_document_version_family("handbook_v2.pdf") == "handbook"
