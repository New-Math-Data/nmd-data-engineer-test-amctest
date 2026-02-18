"""Simple Flask app for PDF viewer with extraction result highlighting."""

import json
import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = "static/uploads"
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB max file size

# Allowed file extensions
ALLOWED_EXTENSIONS = {"pdf", "json"}


def allowed_file(filename):
    """Check if file extension is allowed."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/")
def index():
    """Serve main viewer page."""
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload_files():
    """Handle PDF and JSON file uploads."""
    # Check if files are present
    if "pdf" not in request.files or "json" not in request.files:
        return jsonify({"error": "Both PDF and JSON files are required"}), 400

    pdf_file = request.files["pdf"]
    json_file = request.files["json"]
    locations_file = request.files.get("locations")  # Optional

    # Validate files
    if pdf_file.filename == "" or json_file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not (allowed_file(pdf_file.filename) and allowed_file(json_file.filename)):
        return jsonify({"error": "Invalid file type"}), 400

    if locations_file and locations_file.filename and not allowed_file(locations_file.filename):
        return jsonify({"error": "Invalid locations file type"}), 400

    # Save files
    pdf_filename = secure_filename(pdf_file.filename)
    json_filename = secure_filename(json_file.filename)

    pdf_path = os.path.join(app.config["UPLOAD_FOLDER"], pdf_filename)
    json_path = os.path.join(app.config["UPLOAD_FOLDER"], json_filename)

    pdf_file.save(pdf_path)
    json_file.save(json_path)

    # Read and validate main JSON
    try:
        with open(json_path, "r") as f:
            data = json.load(f)

        # Handle optional locations file
        locations_data = None
        if locations_file and locations_file.filename and locations_file.filename.strip():
            locations_filename = secure_filename(locations_file.filename)
            locations_path = os.path.join(app.config["UPLOAD_FOLDER"], locations_filename)
            locations_file.save(locations_path)

            with open(locations_path, "r") as f:
                locations_data = json.load(f)

            print(f"Locations file loaded: {locations_filename}, entries: {len(locations_data)}")

        # Return file paths and data
        return jsonify(
            {"success": True, "pdf_url": f"/static/uploads/{pdf_filename}", "data": data, "locations": locations_data}
        )

    except json.JSONDecodeError:
        return jsonify({"error": "Invalid JSON file"}), 400


@app.route("/static/uploads/<path:filename>")
def uploaded_file(filename):
    """Serve uploaded files."""
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


if __name__ == "__main__":
    # Create upload directory if it doesn't exist
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    # Run Flask app
    app.run(host="0.0.0.0", port=5000, debug=True)
