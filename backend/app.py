"""Flask application factory and entry point for Assignment Similarity Detector."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from config import Config
from database.db import init_db
from routes.analysis_routes import analysis_bp
from routes.auth_routes import auth_bp
from routes.dashboard_routes import dashboard_bp
from routes.history_routes import history_bp
from routes.report_routes import report_bp
from routes.result_routes import result_bp
from routes.settings_routes import settings_bp
from routes.upload_routes import upload_bp
from services.settings_store import ensure_settings_table, get_settings


def create_app(
    config_class: type[Config] = Config,
    config_overrides: Optional[dict[str, Any]] = None,
) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    if config_overrides:
        app.config.update(config_overrides)

    # Ensure required directories and SQLite tables exist on startup.
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    init_db(app.config["DATABASE_PATH"])
    ensure_settings_table(app.config["DATABASE_PATH"])

    # Hydrate persisted application settings from SQLite into runtime Flask config.
    saved_settings = get_settings(
        db_path=app.config["DATABASE_PATH"],
        app_config=app.config,
    )
    app.config["SIMILARITY_HIGH_THRESHOLD"] = saved_settings["high_threshold"]
    app.config["SIMILARITY_MEDIUM_THRESHOLD"] = saved_settings["medium_threshold"]
    app.config["PASSAGE_SIMILARITY_THRESHOLD"] = saved_settings["passage_threshold"]
    app.config["MAX_FILE_SIZE_BYTES"] = int(
        saved_settings["max_file_size_mb"] * 1024 * 1024
    )
    app.config["ALLOWED_EXTENSIONS"] = frozenset(saved_settings["allowed_extensions"])

    # Configure CORS strictly for allowed React + Vite origins.
    CORS(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ALLOWED_ORIGINS"]}},
        supports_credentials=True,
    )

    # Register modular API blueprints.
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(upload_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(result_bp)

    # Serve the built React frontend (frontend/dist) in unified production deployments.
    frontend_dist = (Path(__file__).resolve().parent.parent / "frontend" / "dist").resolve()

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_frontend(path: str):
        if path.startswith("api/") or path == "api":
            return jsonify({"success": False, "error": "Requested resource not found."}), 404

        if not frontend_dist.is_dir():
            return (
                jsonify(
                    {
                        "success": True,
                        "service": "Assignment Similarity Detector API",
                        "message": "Frontend bundle not built yet. Run `npm --prefix frontend run build`.",
                    }
                ),
                200,
            )

        if path:
            candidate = (frontend_dist / path).resolve()
            if frontend_dist in candidate.parents and candidate.is_file():
                return send_from_directory(str(frontend_dist), path)

        index_file = frontend_dist / "index.html"
        if index_file.is_file():
            return send_from_directory(str(frontend_dist), "index.html")
        return jsonify({"success": False, "error": "Requested resource not found."}), 404

    # Add baseline security headers to every HTTP response.
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    # Centralized JSON error handlers (never expose internal stack traces).
    @app.errorhandler(400)
    def handle_bad_request(err):
        return jsonify({"success": False, "error": "Bad request."}), 400

    @app.errorhandler(404)
    def handle_not_found(err):
        return jsonify({"success": False, "error": "Requested resource not found."}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(err):
        return jsonify({"success": False, "error": "HTTP method not allowed."}), 405

    @app.errorhandler(413)
    def handle_payload_too_large(err):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Uploaded request exceeds the maximum allowed file size limit.",
                }
            ),
            413,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(err):
        if isinstance(err, HTTPException):
            return jsonify({"success": False, "error": err.description}), err.code
        app.logger.exception("Unhandled server error: %s", err)
        return (
            jsonify(
                {
                    "success": False,
                    "error": "An internal server error occurred. Please try again.",
                }
            ),
            500,
        )

    return app


app = create_app()


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", 5001))
    app.run(host=host, port=port, debug=app.config["DEBUG"])
