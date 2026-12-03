"""Unit tests for file upload validation and text extraction (TXT, PDF, DOCX)."""

from __future__ import annotations

import io
from pathlib import Path

import docx
import pymupdf
import pytest
from werkzeug.datastructures import FileStorage

from services.file_reader import (
    FileExtractionError,
    FileValidationError,
    extract_text_from_docx,
    extract_text_from_pdf,
    extract_text_from_txt,
    sanitize_original_filename,
    save_and_extract_upload,
)


def _create_sample_pdf(path: Path, text: str) -> Path:
    """Helper to generate a real PDF file using PyMuPDF."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(path)
    doc.close()
    return path


def _create_sample_docx(path: Path, paragraphs: list[str]) -> Path:
    """Helper to generate a real DOCX file using python-docx."""
    document = docx.Document()
    for para in paragraphs:
        document.add_paragraph(para)
    document.save(str(path))
    return path


def test_extract_text_from_txt(tmp_path: Path):
    txt_file = tmp_path / "student1.txt"
    expected = "A stack is a linear data structure following LIFO."
    txt_file.write_text(expected, encoding="utf-8")

    assert extract_text_from_txt(txt_file) == expected


def test_extract_text_from_pdf(tmp_path: Path):
    pdf_file = _create_sample_pdf(
        tmp_path / "student2.pdf",
        "Binary search works on sorted arrays in logarithmic time.",
    )

    extracted = extract_text_from_pdf(pdf_file)
    assert "Binary search works on sorted arrays" in extracted


def test_extract_text_from_docx(tmp_path: Path):
    docx_file = _create_sample_docx(
        tmp_path / "student3.docx",
        [
            "Operating systems manage hardware resources.",
            "Process scheduling allocates CPU time fairly.",
        ],
    )

    extracted = extract_text_from_docx(docx_file)
    assert "Operating systems manage hardware resources." in extracted
    assert "Process scheduling allocates CPU time fairly." in extracted


def test_save_and_extract_valid_uploads_generates_unique_filenames(tmp_path: Path):
    upload_dir = tmp_path / "uploads"
    content = b"A queue follows the first in first out principle."

    file1 = FileStorage(stream=io.BytesIO(content), filename="asha.txt")
    file2 = FileStorage(stream=io.BytesIO(content), filename="asha.txt")

    res1 = save_and_extract_upload(file1, upload_folder=upload_dir)
    res2 = save_and_extract_upload(file2, upload_folder=upload_dir)

    assert res1.original_filename == "asha.txt"
    assert res1.stored_filename != res2.stored_filename
    assert Path(res1.stored_path).exists()
    assert Path(res2.stored_path).exists()
    assert res1.extracted_text == content.decode("utf-8")


def test_reject_invalid_extension(tmp_path: Path):
    bad_file = FileStorage(stream=io.BytesIO(b"print('hi')"), filename="script.py")
    with pytest.raises(FileValidationError, match="Unsupported file type"):
        save_and_extract_upload(bad_file, upload_folder=tmp_path)


def test_reject_empty_file_and_whitespace_only_file(tmp_path: Path):
    empty_file = FileStorage(stream=io.BytesIO(b""), filename="empty.txt")
    with pytest.raises(FileValidationError, match="empty"):
        save_and_extract_upload(empty_file, upload_folder=tmp_path)

    blank_file = FileStorage(stream=io.BytesIO(b"   \n\t  "), filename="blank.txt")
    with pytest.raises(FileValidationError, match="no readable text"):
        save_and_extract_upload(blank_file, upload_folder=tmp_path)


def test_reject_oversized_file(tmp_path: Path):
    big_file = FileStorage(stream=io.BytesIO(b"a" * 200), filename="large.txt")
    with pytest.raises(FileValidationError, match="exceeds the maximum allowed size"):
        save_and_extract_upload(
            big_file, upload_folder=tmp_path, max_file_size_bytes=100
        )


def test_reject_corrupted_pdf_and_docx(tmp_path: Path):
    corrupt_pdf = FileStorage(
        stream=io.BytesIO(b"not-a-real-pdf-header"), filename="broken.pdf"
    )
    with pytest.raises(FileExtractionError):
        save_and_extract_upload(corrupt_pdf, upload_folder=tmp_path)

    corrupt_docx = FileStorage(
        stream=io.BytesIO(b"not-a-real-zip-docx"), filename="broken.docx"
    )
    with pytest.raises(FileExtractionError):
        save_and_extract_upload(corrupt_docx, upload_folder=tmp_path)

    # Corrupted uploads should be cleaned up from disk.
    assert list(tmp_path.glob("*")) == []


def test_sanitize_prevents_path_traversal():
    cleaned = sanitize_original_filename("../../etc/passwd.txt")
    assert cleaned == "passwd.txt"
    assert ".." not in cleaned
    assert "/" not in cleaned
