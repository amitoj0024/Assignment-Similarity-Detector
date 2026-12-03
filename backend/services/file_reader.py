"""Secure file validation, storage, and text extraction service.

Supports PDF (via PyMuPDF), DOCX (via python-docx), and plain TXT files.
Protects against unsafe filenames, path traversal, oversized uploads, empty
files, and corrupted documents.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional
from zipfile import BadZipFile

import docx
import pymupdf
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from config import Config


class FileReaderError(Exception):
    """Base exception for file upload validation and text extraction errors."""


class FileValidationError(FileReaderError):
    """Raised when an uploaded file fails security, type, size, or emptiness checks."""


class FileExtractionError(FileReaderError):
    """Raised when text cannot be read from a valid but corrupted/unreadable file."""


@dataclass
class ExtractedAssignment:
    """Structured result returned after saving and reading an uploaded assignment."""

    original_filename: str
    stored_filename: str
    stored_path: str
    extension: str
    file_size_bytes: int
    extracted_text: str
    uploaded_at: str


def get_file_extension(filename: str) -> str:
    """Return the normalized lowercase file extension without the leading dot."""
    if not filename or "." not in filename:
        return ""
    return filename.rsplit(".", 1)[1].strip().lower()


def sanitize_original_filename(raw_filename: str) -> str:
    """Sanitize a client-supplied filename to prevent path traversal and invalid chars.

    Raises:
        FileValidationError: If the filename is empty or becomes empty after sanitizing.
    """
    if not raw_filename or not raw_filename.strip():
        raise FileValidationError("Filename cannot be empty.")

    # Reject explicit path traversal patterns before sanitizing.
    if ".." in raw_filename or "/" in raw_filename or "\\" in raw_filename:
        # Take only the basename safely, then sanitize strictly.
        candidate = os.path.basename(raw_filename.replace("\\", "/"))
    else:
        candidate = raw_filename

    cleaned = secure_filename(candidate)
    if not cleaned:
        raise FileValidationError("Filename contains no valid safe characters.")
    return cleaned


def validate_extension(
    filename: str,
    allowed_extensions: Iterable[str] = Config.ALLOWED_EXTENSIONS,
) -> str:
    """Verify the file has an allowed extension and return that extension."""
    ext = get_file_extension(filename)
    allowed_set = {e.lower() for e in allowed_extensions}
    if not ext or ext not in allowed_set:
        allowed_display = ", ".join(sorted(allowed_set))
        raise FileValidationError(
            f"Unsupported file type '.{ext or 'none'}'. Allowed types: {allowed_display}."
        )
    return ext


def generate_unique_filename(clean_filename: str) -> str:
    """Generate a collision-free filename by prefixing a UUID4 token."""
    return f"{uuid.uuid4().hex}_{clean_filename}"


def resolve_safe_upload_path(upload_folder: str | Path, unique_filename: str) -> Path:
    """Ensure the destination path stays strictly inside the configured upload folder."""
    base_dir = Path(upload_folder).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)

    target_path = (base_dir / unique_filename).resolve()
    # Confirm target_path is directly inside base_dir (prevents path traversal).
    if base_dir not in target_path.parents:
        raise FileValidationError("Unsafe upload destination path detected.")
    return target_path


def extract_text_from_txt(file_path: str | Path) -> str:
    """Extract text from a UTF-8 (with fallback encodings) plain-text file."""
    path = Path(file_path)
    raw_bytes = path.read_bytes()
    if not raw_bytes:
        return ""

    # Try common encodings in order; fail cleanly if binary/unreadable.
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(encoding)
            # Guard against binary files renamed to .txt (null bytes are a strong signal).
            if "\x00" in text:
                raise FileExtractionError(
                    "TXT file appears to contain binary/corrupted data."
                )
            return text.strip()
        except UnicodeDecodeError:
            continue

    raise FileExtractionError("Unable to decode text file with supported encodings.")


def extract_text_from_pdf(file_path: str | Path) -> str:
    """Extract text from every page of a PDF file using PyMuPDF."""
    path = Path(file_path)
    try:
        with pymupdf.open(path) as document:
            if document.is_encrypted:
                raise FileExtractionError(
                    f"PDF file '{path.name}' is password-protected or encrypted and cannot be read."
                )
            pages_text = [page.get_text("text") for page in document]
    except FileExtractionError:
        raise
    except Exception as exc:
        raise FileExtractionError(
            f"Failed to read PDF file '{path.name}': file may be corrupted or encrypted."
        ) from exc

    return "\n".join(part.strip() for part in pages_text if part and part.strip()).strip()


def extract_text_from_docx(file_path: str | Path) -> str:
    """Extract text from paragraphs and tables inside a DOCX file."""
    path = Path(file_path)
    try:
        document = docx.Document(str(path))
    except (BadZipFile, Exception) as exc:
        raise FileExtractionError(
            f"Failed to read DOCX file '{path.name}': file may be corrupted or invalid."
        ) from exc

    parts: list[str] = []

    for paragraph in document.paragraphs:
        if paragraph.text and paragraph.text.strip():
            parts.append(paragraph.text.strip())

    # Also capture text placed inside Word tables so submissions using tables are read.
    for table in document.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    return "\n".join(parts).strip()


def extract_text_from_file(file_path: str | Path, extension: Optional[str] = None) -> str:
    """Dispatch text extraction based on file extension."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileValidationError(f"File not found: '{path.name}'.")

    ext = (extension or get_file_extension(path.name)).lower()
    if ext == "txt":
        return extract_text_from_txt(path)
    if ext == "pdf":
        return extract_text_from_pdf(path)
    if ext == "docx":
        return extract_text_from_docx(path)

    raise FileValidationError(f"Unsupported file type '.{ext}'.")


def save_and_extract_upload(
    file_storage: FileStorage,
    upload_folder: str | Path = Config.UPLOAD_FOLDER,
    max_file_size_bytes: int = Config.MAX_FILE_SIZE_BYTES,
    allowed_extensions: Iterable[str] = Config.ALLOWED_EXTENSIONS,
    allow_empty_text: bool = False,
) -> ExtractedAssignment:
    """Validate, securely store, and extract text from a Werkzeug FileStorage upload.

    Args:
        file_storage: Uploaded file object from Flask's `request.files`.
        upload_folder: Target directory where uploaded files are stored.
        max_file_size_bytes: Maximum allowed size per file in bytes.
        allowed_extensions: Collection of permitted lowercase file extensions.
        allow_empty_text: If False, raises FileValidationError when extracted text is empty.

    Returns:
        ExtractedAssignment with safe metadata and original extracted text.
    """
    if file_storage is None or not file_storage.filename:
        raise FileValidationError("No file provided.")

    clean_name = sanitize_original_filename(file_storage.filename)
    ext = validate_extension(clean_name, allowed_extensions)

    # Read bytes once to accurately verify non-zero size and size limit.
    stream = file_storage.stream
    stream.seek(0)
    data = stream.read(max_file_size_bytes + 1)

    if len(data) == 0:
        raise FileValidationError(f"File '{clean_name}' is empty (0 bytes).")

    if len(data) > max_file_size_bytes:
        max_mb = round(max_file_size_bytes / (1024 * 1024), 2)
        raise FileValidationError(
            f"File '{clean_name}' exceeds the maximum allowed size of {max_mb} MB."
        )

    unique_name = generate_unique_filename(clean_name)
    saved_path = resolve_safe_upload_path(upload_folder, unique_name)

    try:
        saved_path.write_bytes(data)
        extracted_text = extract_text_from_file(saved_path, extension=ext)
    except Exception:
        # Clean up partially saved/corrupted file so uploads/ stays tidy.
        if saved_path.exists():
            saved_path.unlink(missing_ok=True)
        raise

    if not allow_empty_text and not extracted_text.strip():
        saved_path.unlink(missing_ok=True)
        raise FileValidationError(
            f"File '{clean_name}' contains no readable text."
        )

    uploaded_at = datetime.now(timezone.utc).isoformat()

    return ExtractedAssignment(
        original_filename=clean_name,
        stored_filename=unique_name,
        stored_path=str(saved_path),
        extension=ext,
        file_size_bytes=len(data),
        extracted_text=extracted_text,
        uploaded_at=uploaded_at,
    )
