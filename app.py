# app.py
# Study Material Website (Flask)
# Features:
# - Public library with categories, search, preview & download
# - Admin-only upload & management (single password)
# - Upload local PDFs with optional thumbnail image OR link external resource (Google Drive/YouTube/Any URL)
# - SQLite database, no external dependencies beyond Flask
#
# Run locally:
#   1) python -m venv venv && venv/Scripts/activate (Windows) OR source venv/bin/activate (macOS/Linux)
#   2) pip install flask
#   3) (optional) set environment variable ADMIN_PASSWORD to override default
#   4) python app.py
#   5) Open http://127.0.0.1:5000
#
# Default admin password: LYSIVIN0007+   (change with env var ADMIN_PASSWORD)

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from werkzeug.utils import secure_filename

from flask import (
    Flask, request, redirect, url_for, session, send_from_directory,
    flash, render_template, g, abort
)

# ---------------- Config ----------------
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / "uploads"
THUMB_FOLDER = UPLOAD_FOLDER / "thumbs"
DB_PATH = BASE_DIR / "database.db"

ALLOWED_DOCS = {".pdf"}  # extend if needed: ".docx", ".pptx"
ALLOWED_IMAGES = {".png", ".jpg", ".jpeg", ".webp"}

def getenv_admin_password():
    # Default as requested; can override via env variable
    return os.getenv("ADMIN_PASSWORD", "LYSIVIN0007+")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY", "change-this-secret"),
    MAX_CONTENT_LENGTH=50 * 1024 * 1024,  # 50MB
    UPLOAD_FOLDER=str(UPLOAD_FOLDER),
)

# Ensure folders exist
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
THUMB_FOLDER.mkdir(parents=True, exist_ok=True)

# ---------------- Database helpers ----------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            slug TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS materials (
    drive_link TEXT,
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            author TEXT,
            category_id INTEGER,
            file_path TEXT,          -- path inside /uploads for local file
            external_url TEXT,       -- alternative to file_path
            thumb_path TEXT,         -- optional image path
            created_at TEXT NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories(id)
        );
        CREATE INDEX IF NOT EXISTS idx_materials_title ON materials(title);
        CREATE INDEX IF NOT EXISTS idx_materials_category ON materials(category_id);
        """
    )
    db.commit()

def slugify(name: str) -> str:
    return "".join(c.lower() if c.isalnum() else "-" for c in name).strip("-")

@app.before_request
def ensure_db():
    # Initialize DB if missing
    if not DB_PATH.exists():
        init_db()

# ---------------- Auth (simple) ----------------
def is_admin():
    return session.get("is_admin") is True

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        password = request.form.get("password", "")
        if password == getenv_admin_password():
            session["is_admin"] = True
            flash("Logged in as admin.", "success")
            return redirect(url_for("admin_dashboard"))
        flash("Invalid password.", "danger")
    return render_template("admin_login.html")

@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    flash("Logged out.", "info")
    return redirect(url_for("index"))

# ---------------- Public routes ----------------
@app.route("/")
def index():
    db = get_db()
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()

    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()

    sql = "SELECT m.*, c.name as category_name, c.slug as category_slug FROM materials m LEFT JOIN categories c ON m.category_id = c.id"
    clauses = []
    params = []
    if q:
        clauses.append("(m.title LIKE ? OR m.description LIKE ? OR m.author LIKE ?)")
        k = f"%{q}%"
        params.extend([k, k, k])
    if category:
        clauses.append("c.slug = ?")
        params.append(category)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY datetime(m.created_at) DESC"

    materials = get_db().execute(sql, params).fetchall()

    return render_template("index.html", categories=categories, materials=materials, q=q, selected_category=category)

@app.route("/category/<slug>")
def view_category(slug):
    db = get_db()
    cat = db.execute("SELECT * FROM categories WHERE slug = ?", (slug,)).fetchone()
    if not cat:
        abort(404)
    materials = db.execute(
        """
        SELECT m.*, c.name as category_name, c.slug as category_slug 
        FROM materials m 
        LEFT JOIN categories c ON m.category_id = c.id
        WHERE c.id = ?
        ORDER BY datetime(m.created_at) DESC
        """,
        (cat["id"],),
    ).fetchall()
    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
    return render_template("index.html", categories=categories, materials=materials, q="", selected_category=slug)

@app.route("/material/<int:mid>")
def material_detail(mid):
    db = get_db()
    m = db.execute(
        """
        SELECT m.*, c.name as category_name, c.slug as category_slug
        FROM materials m LEFT JOIN categories c ON m.category_id = c.id
        WHERE m.id = ?
        """,
        (mid,),
    ).fetchone()
    if not m:
        abort(404)
    return render_template("material.html", m=m)

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    # Publicly serve uploaded files (PDFs and thumbs)
    safe_path = (UPLOAD_FOLDER / filename).resolve()
    if not str(safe_path).startswith(str(UPLOAD_FOLDER.resolve())):
        abort(403)
    if not safe_path.exists():
        abort(404)
    return send_from_directory(UPLOAD_FOLDER, filename, as_attachment=False)

@app.route("/download/<int:mid>")
def download_material(mid):
    db = get_db()
    m = db.execute("SELECT * FROM materials WHERE id = ?", (mid,)).fetchone()
    if not m:
        abort(404)
    if m["file_path"]:
        # serve as download
        filename = m["file_path"]
        path = (UPLOAD_FOLDER / filename).resolve()
        if not path.exists():
            abort(404)
        return send_from_directory(UPLOAD_FOLDER, filename, as_attachment=True)
    elif m["external_url"]:
        # Redirect to external URL
        return redirect(m["external_url"])
    abort(404)

# ---------------- Admin routes ----------------
@app.route("/admin")
def admin_dashboard():
    if not is_admin():
        return redirect(url_for("admin_login"))
    db = get_db()
    cat_count = db.execute("SELECT COUNT(*) AS n FROM categories").fetchone()["n"]
    mat_count = db.execute("SELECT COUNT(*) AS n FROM materials").fetchone()["n"]
    return render_template("admin_dashboard.html", cat_count=cat_count, mat_count=mat_count)

@app.route("/admin/categories", methods=["GET", "POST"])
def admin_categories():
    if not is_admin():
        return redirect(url_for("admin_login"))
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name:
            try:
                db.execute("INSERT INTO categories(name, slug) VALUES(?,?)", (name, slugify(name)))
                db.commit()
                flash("Category added.", "success")
            except sqlite3.IntegrityError:
                flash("Category already exists.", "warning")
        else:
            flash("Name is required.", "danger")
        return redirect(url_for("admin_categories"))
    cats = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
    return render_template("admin_categories.html", categories=cats)

def allowed_file(filename, allowed_exts):
    return "." in filename and (Path(filename).suffix.lower() in allowed_exts)

@app.route("/admin/materials", methods=["GET"])
def admin_materials():
    if not is_admin():
        return redirect(url_for("admin_login"))
    db = get_db()
    materials = db.execute(
        """
        SELECT m.*, c.name as category_name 
        FROM materials m LEFT JOIN categories c ON m.category_id = c.id
        ORDER BY datetime(m.created_at) DESC
        """
    ).fetchall()
    return render_template("admin_materials.html", materials=materials)

@app.route("/admin/upload", methods=["GET", "POST"])
def admin_upload():
    if not is_admin():
        return redirect(url_for("admin_login"))
    db = get_db()
    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        author = request.form.get("author", "").strip()
        category_id = request.form.get("category_id") or None
        external_url = request.form.get("external_url", "").strip()
        file = request.files.get("file")
        thumb = request.files.get("thumb")

        if not title:
            flash("Title is required.", "danger")
            return redirect(url_for("admin_upload"))

        # Validate URL if provided
        if external_url:
            try:
                parsed = urlparse(external_url)
                if parsed.scheme not in ("http", "https"):
                    raise ValueError
            except Exception:
                flash("Invalid external URL.", "danger")
                return redirect(url_for("admin_upload"))

        file_path = None
        if file and file.filename:
            if not allowed_file(file.filename, ALLOWED_DOCS):
                flash("Only PDF files are allowed.", "danger")
                return redirect(url_for("admin_upload"))
            fname = secure_filename(file.filename)
            # make filename unique
            unique = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}_{fname}"
            dest = UPLOAD_FOLDER / unique
            file.save(dest)
            file_path = dest.relative_to(UPLOAD_FOLDER).as_posix()

        thumb_path = None
        if thumb and thumb.filename:
            if not allowed_file(thumb.filename, ALLOWED_IMAGES):
                flash("Thumbnail must be PNG/JPG/WEBP.", "danger")
                return redirect(url_for("admin_upload"))
            tname = secure_filename(thumb.filename)
            unique_t = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}_{tname}"
            tdest = THUMB_FOLDER / unique_t
            thumb.save(tdest)
            thumb_path = Path("thumbs") / unique_t
            thumb_path = thumb_path.as_posix()

        if not file_path and not external_url:
            flash("Either upload a PDF or provide an external URL.", "danger")
            return redirect(url_for("admin_upload"))

        db.execute(
            """
            INSERT INTO materials (title, description, author, category_id, file_path, external_url, thumb_path, created_at)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                title,
                description or None,
                author or None,
                int(category_id) if category_id else None,
                file_path,
                external_url or None,
                thumb_path,
                datetime.utcnow().isoformat()
            )
        )
        db.commit()
        flash("Material saved.", "success")
        return redirect(url_for("admin_materials"))

    return render_template("admin_upload.html", categories=categories)

@app.route("/admin/delete/<int:mid>", methods=["POST"])
def admin_delete(mid):
    if not is_admin():
        return redirect(url_for("admin_login"))
    db = get_db()
    m = db.execute("SELECT * FROM materials WHERE id = ?", (mid,)).fetchone()
    if not m:
        flash("Not found.", "warning")
        return redirect(url_for("admin_materials"))
    # remove files if exist
    if m["file_path"]:
        try:
            (UPLOAD_FOLDER / m["file_path"]).unlink(missing_ok=True)
        except Exception:
            pass
    if m["thumb_path"]:
        try:
            (UPLOAD_FOLDER / m["thumb_path"]).unlink(missing_ok=True)
        except Exception:
            pass
    db.execute("DELETE FROM materials WHERE id = ?", (mid,))
    db.commit()
    flash("Deleted.", "info")
    return redirect(url_for("admin_materials"))

# ------------- CLI helper -------------
@app.cli.command("seed")
def seed():
    """Seed with sample categories and example links"""
    init_db()
    db = get_db()
    cats = ["Academics", "Admission", "Concept Books", "Question Bank", "Notes", "Past Papers"]
    for name in cats:
        try:
            db.execute("INSERT INTO categories(name, slug) VALUES(?,?)", (name, slugify(name)))
        except sqlite3.IntegrityError:
            pass
    db.commit()
    print("Seeded categories.")

if __name__ == "__main__":
    app.run(debug=True)
