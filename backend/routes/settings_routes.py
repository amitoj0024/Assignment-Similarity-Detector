"""Flask routes for reading and persisting teacher/application settings."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request, session

from database.db import get_connection, get_default_teacher_id, get_user_by_id
from services.settings_store import get_settings, update_settings

settings_bp = Blueprint("settings_bp", __name__)


def _check_teacher_permission():
    """Verify teacher/admin role whenever a user session is active."""
    user_id = session.get("user_id")
    if user_id is None:
        return None, None
    user = get_user_by_id(int(user_id), db_path=current_app.config["DATABASE_PATH"])
    if user is None or user.get("role") not in ("teacher", "admin"):
        return None, (
            jsonify(
                {
                    "success": False,
                    "error": "Forbidden: teacher permission is required to modify settings.",
                }
            ),
            403,
        )
    return int(user["id"]), None


def _resolve_active_profile(db_path: str) -> dict | None:
    user_id = session.get("user_id")
    if user_id is not None:
        user = get_user_by_id(int(user_id), db_path=db_path)
        if user is not None:
            return user
    default_id = get_default_teacher_id(db_path=db_path)
    return get_user_by_id(default_id, db_path=db_path) if default_id is not None else None


@settings_bp.route("/api/settings", methods=["GET"])
def fetch_settings():
    """Return persisted application settings along with the active teacher profile."""
    db_path = current_app.config["DATABASE_PATH"]
    settings = get_settings(db_path=db_path, app_config=current_app.config)
    profile = _resolve_active_profile(db_path)
    return (
        jsonify(
            {
                "success": True,
                "settings": settings,
                "profile": profile,
            }
        ),
        200,
    )


@settings_bp.route("/api/settings", methods=["PUT"])
def save_settings():
    """Validate and save updated thresholds, upload preferences, and teacher profile."""
    user_id, auth_error = _check_teacher_permission()
    if auth_error is not None:
        return auth_error

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return (
            jsonify({"success": False, "error": "Request body must be a JSON object."}),
            400,
        )

    db_path = current_app.config["DATABASE_PATH"]
    settings_payload = payload.get("settings") if isinstance(payload.get("settings"), dict) else payload

    try:
        saved = update_settings(
            updates=settings_payload,
            db_path=db_path,
            app_config=current_app.config,
        )
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400

    # Sync runtime Flask config values for thresholds & upload preferences.
    current_app.config["SIMILARITY_HIGH_THRESHOLD"] = saved["high_threshold"]
    current_app.config["SIMILARITY_MEDIUM_THRESHOLD"] = saved["medium_threshold"]
    current_app.config["PASSAGE_SIMILARITY_THRESHOLD"] = saved["passage_threshold"]
    current_app.config["MAX_FILE_SIZE_BYTES"] = int(saved["max_file_size_mb"] * 1024 * 1024)
    current_app.config["ALLOWED_EXTENSIONS"] = frozenset(saved["allowed_extensions"])

    # Optionally update teacher profile name if included.
    profile_update = payload.get("profile")
    if isinstance(profile_update, dict) and "name" in profile_update:
        target_id = user_id or get_default_teacher_id(db_path=db_path)
        new_name = str(profile_update.get("name") or "").strip()
        if len(new_name) < 2 or len(new_name) > 100:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Profile name must be between 2 and 100 characters.",
                    }
                ),
                400,
            )
        if target_id is not None:
            with get_connection(db_path) as conn:
                conn.execute(
                    "UPDATE users SET name = ? WHERE id = ?",
                    (new_name, int(target_id)),
                )
                conn.commit()

    profile = _resolve_active_profile(db_path)
    return (
        jsonify(
            {
                "success": True,
                "message": "Settings updated successfully.",
                "settings": saved,
                "profile": profile,
            }
        ),
        200,
    )
