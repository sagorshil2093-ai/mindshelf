# Study Material Library (Flask)

A simple, clean study materials website.

## Features
- Public library with **categories**, **search**, **preview** and **download**
- **Admin-only** upload and management
- Upload local **PDFs** with optional **thumbnail** image
- Or provide an **external URL** (Google Drive, YouTube, any link)
- **SQLite** database, only dependency is **Flask**

## Quickstart
```bash
python -m venv venv
# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

pip install flask

# Optional: set your own admin password
# PowerShell (Windows):
setx ADMIN_PASSWORD "YourStrongPassword"
# macOS/Linux (temporary for current shell):
export ADMIN_PASSWORD="YourStrongPassword"

# Run
python app.py
# Visit: http://127.0.0.1:5000
```

## Admin
- Login: `/admin/login`
- Default password: `LYSIVIN0007+`
- Change it by setting the `ADMIN_PASSWORD` environment variable before running.

## Seed categories (optional)
```bash
flask --app app.py seed
```

## Deploying
- **Render/Railway**: good for Flask + SQLite. Add **Environment Variables**: `ADMIN_PASSWORD`, `SECRET_KEY`.  
- **Vercel**: for static frontends. For this backend, use Vercel serverless with Python or host on Render, Railway, or a VPS.
- **Gunicorn** (production example):
```bash
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:8000 app:app
```

## Notes
- Files stored under `/uploads`. Thumbnails under `/uploads/thumbs`.
- Allowed docs: `.pdf`. You can extend in `ALLOWED_DOCS` in `app.py`.
- Max file size is 50MB (change `MAX_CONTENT_LENGTH`).

Enjoy!
