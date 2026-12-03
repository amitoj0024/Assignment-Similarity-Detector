"""Flask application factory and entry point for Assignment Similarity Detector."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from config import Config
from database.db import init_db
from routes.analysis_routes import analysis_bp
from routes.result_routes import result_bp
from routes.upload_routes import upload_bp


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

    # Configure CORS strictly for allowed React + Vite origins.
    CORS(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ALLOWED_ORIGINS"]}},
        supports_credentials=True,
    )

    # Register modular API blueprints.
    app.register_blueprint(upload_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(result_bp)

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
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=app.config["DEBUG"])
