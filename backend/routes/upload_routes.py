"""Flask routes for uploading and listing student assignments."""

from __future__ import annotations

from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, session

from database.db import (
    clear_all_assignments_and_results,
    get_assignment_by_id,
    get_connection,
    get_user_by_id,
    insert_assignment,
    list_assignments,
)
from services.file_reader import (
    FileExtractionError,
    FileValidationError,
    sanitize_original_filename,
    save_and_extract_upload,
)
from services.preprocessing import count_words

upload_bp = Blueprint("upload_bp", __name__)


def _check_teacher_permission():
    """Verify teacher/admin role from the database whenever a user session is active.

    Never trusts client-supplied role fields or headers.
    """
    user_id = session.get("user_id")
    if user_id is None:
        return None, None
    user = get_user_by_id(int(user_id), db_path=current_app.config["DATABASE_PATH"])
    if user is None or user.get("role") not in ("teacher", "admin"):
        return None, (
            jsonify(
                {
                    "success": False,
                    "error": "Forbidden: teacher permission is required for this operation.",
                }
            ),
            403,
        )
    return int(user["id"]), None


@upload_bp.route("/api/upload", methods=["POST"])
def upload_assignments():
    """Upload one or more PDF/DOCX/TXT files (multipart) or pasted text submissions (JSON)."""
    owner_id, auth_error = _check_teacher_permission()
    if auth_error is not None:
        return auth_error

    db_path = current_app.config["DATABASE_PATH"]
    upload_folder = current_app.config["UPLOAD_FOLDER"]
    max_file_size = current_app.config["MAX_FILE_SIZE_BYTES"]
    allowed_extensions = current_app.config["ALLOWED_EXTENSIONS"]

    # Mode 1: Multipart file upload (PDF, DOCX, TXT)
    if request.files:
        # Collect every supported field name before filtering empty placeholders.
        # Picking the first non-empty list would ignore real files submitted under
        # a different field when a browser also posts an empty file input.
        uploaded_files: list = []
        for field in ("files", "files[]", "file"):
            uploaded_files.extend(request.files.getlist(field))
        if not uploaded_files:
            uploaded_files = [
                f for key in request.files for f in request.files.getlist(key)
            ]

        # Filter out empty browser file input placeholders
        uploaded_files = [f for f in uploaded_files if f and f.filename]
        if not uploaded_files:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "No valid files were provided. Attach files under the 'files' field.",
                    }
                ),
                400,
            )

        saved_assignments = []
        errors = []

        for file_storage in uploaded_files:
            try:
                extracted = save_and_extract_upload(
                    file_storage=file_storage,
                    upload_folder=upload_folder,
                    max_file_size_bytes=max_file_size,
                    allowed_extensions=allowed_extensions,
                )
                record = insert_assignment(
                    filename=extracted.original_filename,
                    stored_filename=extracted.stored_filename,
                    extracted_text=extracted.extracted_text,
                    user_id=owner_id,
                    uploaded_at=extracted.uploaded_at,
                    db_path=db_path,
                )
                record["word_count"] = count_words(record["extracted_text"])
                record["file_size_bytes"] = extracted.file_size_bytes
                saved_assignments.append(record)
            except (FileValidationError, FileExtractionError) as exc:
                errors.append(
                    {
                        "filename": file_storage.filename or "unknown",
                        "error": str(exc),
                    }
                )

        if not saved_assignments:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": errors[0]["error"] if errors else "Upload failed.",
                        "errors": errors,
                    }
                ),
                400,
            )

        return (
            jsonify(
                {
                    "success": True,
                    "message": f"Uploaded {len(saved_assignments)} assignment(s) successfully.",
                    "assignments": saved_assignments,
                    "errors": errors,
                }
            ),
            201,
        )

    # Mode 2: JSON pasted submissions (used when teachers paste text directly in the UI)
    if request.is_json:
        raw_payload = request.get_json(silent=True)
        if not isinstance(raw_payload, dict):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Request body must be a JSON object with an 'assignments' list.",
                    }
                ),
                400,
            )
        payload = raw_payload
        items = payload.get("assignments")
        if not isinstance(items, list) or not items:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Provide a non-empty 'assignments' list with filename and text.",
                    }
                ),
                400,
            )

        saved_assignments = []
        errors = []

        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append({"index": idx, "error": "Invalid assignment object."})
                continue

            raw_name = str(item.get("filename") or f"student_{idx + 1}.txt")
            raw_text = item.get("text")
            if raw_text is None:
                raw_text = ""
            if not isinstance(raw_text, str):
                errors.append({"filename": raw_name, "error": "Text must be a string."})
                continue

            if len(raw_text.encode("utf-8")) > max_file_size:
                errors.append(
                    {
                        "filename": raw_name,
                        "error": "Submitted text exceeds the maximum allowed size.",
                    }
                )
                continue

            try:
                clean_name = sanitize_original_filename(raw_name)
                if "." not in clean_name:
                    clean_name = f"{clean_name}.txt"
            except FileValidationError as exc:
                errors.append({"filename": raw_name, "error": str(exc)})
                continue

            record = insert_assignment(
                filename=clean_name,
                stored_filename=None,
                extracted_text=raw_text.strip(),
                user_id=owner_id,
                db_path=db_path,
            )
            record["word_count"] = count_words(record["extracted_text"])
            saved_assignments.append(record)

        if not saved_assignments:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": errors[0]["error"] if errors else "No valid assignments submitted.",
                        "errors": errors,
                    }
                ),
                400,
            )

        return (
            jsonify(
                {
                    "success": True,
                    "message": f"Saved {len(saved_assignments)} assignment(s) successfully.",
                    "assignments": saved_assignments,
                    "errors": errors,
                }
            ),
            201,
        )

    return (
        jsonify(
            {
                "success": False,
                "error": "Unsupported request format. Upload files via multipart/form-data or send JSON.",
            }
        ),
        400,
    )


@upload_bp.route("/api/assignments", methods=["GET"])
def get_all_assignments():
    """Return all uploaded assignments stored in SQLite."""
    db_path = current_app.config["DATABASE_PATH"]
    records = list_assignments(db_path=db_path)
    for item in records:
        item["word_count"] = count_words(item.get("extracted_text", ""))

    return (
        jsonify(
            {
                "success": True,
                "count": len(records),
                "assignments": records,
            }
        ),
        200,
    )


@upload_bp.route("/api/assignments/<int:assignment_id>", methods=["DELETE"])
def delete_single_assignment(assignment_id: int):
    """Delete a single uploaded assignment and remove its stored file if present."""
    _, auth_error = _check_teacher_permission()
    if auth_error is not None:
        return auth_error

    db_path = current_app.config["DATABASE_PATH"]
    record = get_assignment_by_id(assignment_id, db_path=db_path)
    if record is None:
        return (
            jsonify({"success": False, "error": f"Assignment {assignment_id} not found."}),
            404,
        )

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM assignments WHERE id = ?", (assignment_id,))
        conn.commit()

    stored_name = record.get("stored_filename")
    if stored_name:
        upload_folder = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
        candidate = (upload_folder / Path(stored_name).name).resolve()
        if candidate.parent == upload_folder and candidate.is_file():
            candidate.unlink(missing_ok=True)

    return (
        jsonify(
            {
                "success": True,
                "message": f"Deleted assignment '{record['filename']}' successfully.",
                "deleted_id": assignment_id,
            }
        ),
        200,
    )


@upload_bp.route("/api/clear", methods=["DELETE", "POST"])
def clear_logs_and_uploads():
    """Clear stored assignments, similarity results, matched passages, and uploaded files."""
    _, auth_error = _check_teacher_permission()
    if auth_error is not None:
        return auth_error

    db_path = current_app.config["DATABASE_PATH"]
    upload_folder = Path(current_app.config["UPLOAD_FOLDER"]).resolve()

    deleted_counts = clear_all_assignments_and_results(db_path=db_path)

    files_removed = 0
    if upload_folder.exists() and upload_folder.is_dir():
        for entry in upload_folder.iterdir():
            if entry.is_file() and entry.name != ".gitkeep":
                entry.unlink(missing_ok=True)
                files_removed += 1

    return (
        jsonify(
            {
                "success": True,
                "message": "Cleared all uploaded assignments and similarity logs.",
                "deleted": {
                    **deleted_counts,
                    "files_removed": files_removed,
                },
            }
        ),
        200,
    )
