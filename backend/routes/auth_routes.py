"""Flask routes for teacher authentication and profile management."""

from __future__ import annotations

import re
import sqlite3

from flask import Blueprint, current_app, jsonify, make_response, request, session
from itsdangerous import BadSignature, URLSafeSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import (
    create_user,
    get_connection,
    get_user_by_id,
    verify_user_credentials,
)

auth_bp = Blueprint("auth_bp", __name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ACCOUNT_COOKIE_NAME = "similix_acct"


def _account_serializer() -> URLSafeSerializer:
    return URLSafeSerializer(
        current_app.config["SECRET_KEY"],
        salt="similix-teacher-account-v1",
    )


def _build_signed_account_token(user_id: int, db_path: str) -> str | None:
    """Create a tamper-proof server-signed token holding the user's hashed record."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT name, email, password_hash, role FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
    if row is None:
        return None

    return _account_serializer().dumps(
        {
            "name": row["name"],
            "email": row["email"],
            "password_hash": row["password_hash"],
            "role": row["role"],
        }
    )


def _attach_signed_account_cookie(response, token: str | None) -> None:
    """Attach the signed account token as an HttpOnly cookie."""
    if not token:
        return
    response.set_cookie(
        _ACCOUNT_COOKIE_NAME,
        token,
        httponly=True,
        secure=bool(current_app.config.get("SESSION_COOKIE_SECURE", False)),
        samesite=current_app.config.get("SESSION_COOKIE_SAMESITE", "Lax"),
        max_age=60 * 60 * 24 * 30,  # 30 days
    )


def _restore_user_from_signed_cookie(email: str, password: str, db_path: str):
    """If SQLite was reset on a serverless cold-start, verify against the signed cookie/header."""
    token = request.cookies.get(_ACCOUNT_COOKIE_NAME) or request.headers.get("X-Similix-Account")
    if not token:
        return None
    try:
        data = _account_serializer().loads(token)
    except BadSignature:
        return None

    if not isinstance(data, dict):
        return None
    if str(data.get("email", "")).strip().lower() != email:
        return None

    pw_hash = str(data.get("password_hash") or "")
    if not pw_hash or not check_password_hash(pw_hash, password):
        return None

    role = data.get("role") if data.get("role") in ("teacher", "admin", "student") else "teacher"
    name = str(data.get("name") or "Teacher").strip()

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id, name, email, role FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if existing is not None:
            return dict(existing)

        cursor = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (name, email, pw_hash, role),
        )
        conn.commit()
        return {
            "id": int(cursor.lastrowid),
            "name": name,
            "email": email,
            "role": role,
        }


@auth_bp.route("/api/auth/register", methods=["POST"])
def register_teacher():
    """Register a new teacher account with securely hashed credentials."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return (
            jsonify({"success": False, "error": "Request body must be a JSON object."}),
            400,
        )
    name = str(payload.get("name") or "").strip()
    email = str(payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""

    if len(name) < 2 or len(name) > 100:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Name must be between 2 and 100 characters.",
                }
            ),
            400,
        )

    if not _EMAIL_RE.match(email):
        return (
            jsonify({"success": False, "error": "Please provide a valid email address."}),
            400,
        )

    if not isinstance(password, str) or len(password) < 8:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Password must be at least 8 characters long.",
                }
            ),
            400,
        )

    db_path = current_app.config["DATABASE_PATH"]
    try:
        # Always assign 'teacher' on public registration (never trust client-supplied role).
        user = create_user(
            name=name,
            email=email,
            password=password,
            role="teacher",
            db_path=db_path,
        )
    except sqlite3.IntegrityError:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "An account with this email address already exists.",
                }
            ),
            409,
        )

    session["user_id"] = user["id"]
    account_token = _build_signed_account_token(user["id"], db_path)
    response = make_response(
        jsonify(
            {
                "success": True,
                "message": "Account created successfully.",
                "user": user,
                "account_token": account_token,
            }
        ),
        201,
    )
    _attach_signed_account_cookie(response, account_token)
    return response


@auth_bp.route("/api/auth/login", methods=["POST"])
def login():
    """Authenticate a teacher with email and password and start a server session."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return (
            jsonify({"success": False, "error": "Request body must be a JSON object."}),
            400,
        )
    email = str(payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""

    if not email or not isinstance(password, str) or not password:
        return (
            jsonify({"success": False, "error": "Email and password are required."}),
            400,
        )

    db_path = current_app.config["DATABASE_PATH"]
    user = verify_user_credentials(email=email, password=password, db_path=db_path)
    if user is None:
        user = _restore_user_from_signed_cookie(email=email, password=password, db_path=db_path)
    if user is None:
        return (
            jsonify({"success": False, "error": "Invalid email or password."}),
            401,
        )

    session["user_id"] = user["id"]
    account_token = _build_signed_account_token(user["id"], db_path)
    response = make_response(
        jsonify(
            {
                "success": True,
                "message": "Logged in successfully.",
                "user": user,
                "account_token": account_token,
            }
        ),
        200,
    )
    _attach_signed_account_cookie(response, account_token)
    return response


@auth_bp.route("/api/auth/logout", methods=["POST"])
def logout():
    """Clear the active server-side session."""
    session.clear()
    return jsonify({"success": True, "message": "Logged out successfully."}), 200


@auth_bp.route("/api/auth/me", methods=["GET"])
def current_user():
    """Return the currently authenticated user's profile, or 401 if not logged in."""
    user_id = session.get("user_id")
    if user_id is None:
        return (
            jsonify(
                {
                    "success": False,
                    "authenticated": False,
                    "user": None,
                    "error": "Not authenticated.",
                }
            ),
            401,
        )

    user = get_user_by_id(int(user_id), db_path=current_app.config["DATABASE_PATH"])
    if user is None:
        session.clear()
        return (
            jsonify(
                {
                    "success": False,
                    "authenticated": False,
                    "user": None,
                    "error": "Session expired or user no longer exists.",
                }
            ),
            401,
        )

    return jsonify({"success": True, "authenticated": True, "user": user}), 200


@auth_bp.route("/api/auth/profile", methods=["PUT"])
def update_profile():
    """Update the authenticated user's display name or password."""
    user_id = session.get("user_id")
    if user_id is None:
        return (
            jsonify({"success": False, "error": "Authentication required."}),
            401,
        )

    db_path = current_app.config["DATABASE_PATH"]
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return (
            jsonify({"success": False, "error": "Request body must be a JSON object."}),
            400,
        )

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, name, email, password_hash, role FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if row is None:
            session.clear()
            return jsonify({"success": False, "error": "User not found."}), 404

        new_name = row["name"]
        if "name" in payload:
            candidate_name = str(payload.get("name") or "").strip()
            if len(candidate_name) < 2 or len(candidate_name) > 100:
                return (
                    jsonify(
                        {
                            "success": False,
                            "error": "Name must be between 2 and 100 characters.",
                        }
                    ),
                    400,
                )
            new_name = candidate_name

        new_pw_hash = row["password_hash"]
        if "new_password" in payload and payload["new_password"]:
            current_pw = payload.get("current_password") or ""
            new_pw = payload.get("new_password") or ""
            if not isinstance(current_pw, str) or not check_password_hash(
                row["password_hash"], current_pw
            ):
                return (
                    jsonify(
                        {
                            "success": False,
                            "error": "Current password is incorrect.",
                        }
                    ),
                    400,
                )
            if not isinstance(new_pw, str) or len(new_pw) < 8:
                return (
                    jsonify(
                        {
                            "success": False,
                            "error": "New password must be at least 8 characters long.",
                        }
                    ),
                    400,
                )
            new_pw_hash = generate_password_hash(new_pw)

        conn.execute(
            "UPDATE users SET name = ?, password_hash = ? WHERE id = ?",
            (new_name, new_pw_hash, int(user_id)),
        )
        conn.commit()

    updated = get_user_by_id(int(user_id), db_path=db_path)
    account_token = _build_signed_account_token(int(user_id), db_path)
    response = make_response(
        jsonify(
            {
                "success": True,
                "message": "Profile updated successfully.",
                "user": updated,
                "account_token": account_token,
            }
        ),
        200,
    )
    _attach_signed_account_cookie(response, account_token)
    return response
