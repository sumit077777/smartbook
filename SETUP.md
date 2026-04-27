# SmartBook — Setup Guide

## Prerequisites

- Python 3.11+
- PostgreSQL 15+
- Redis (for Celery task queue)

## 1. Install dependencies

```bash
pip install -r requirements.txt
```

## 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your database, SMTP, and Zoom credentials
```

## 3. Create the database

```bash
# Create a PostgreSQL database
createdb smartbook

# Initialize tables
python setup.py
```

Or using Flask-Migrate:

```bash
flask db init       # only first time
flask db migrate -m "initial"
flask db upgrade
```

## 4. Run the development server

```bash
python run.py
```

Visit: http://localhost:5000

## 5. Run Celery worker (for async email/PDF)

```bash
celery -A celery_worker.celery worker --loglevel=info
```

## 6. Zoom Integration (optional)

1. Go to https://marketplace.zoom.us and create an OAuth app
2. Set redirect URI to: `http://localhost:5000/dashboard/zoom/callback`
3. Add `ZOOM_CLIENT_ID` and `ZOOM_CLIENT_SECRET` to `.env`
4. In the dashboard → Settings → Connect Zoom Account

## Project Structure

```
smartbook/
├── app/
│   ├── __init__.py          # App factory, extensions
│   ├── forms.py             # WTForms
│   ├── models/              # SQLAlchemy models
│   ├── routes/              # Flask blueprints
│   ├── services/            # Business logic
│   ├── templates/           # Jinja2 HTML
│   └── static/              # CSS, JS, uploads
├── migrations/              # Alembic migrations
├── config.py
├── run.py
├── setup.py
├── celery_worker.py
└── requirements.txt
```

## Default Credentials (development)

- Email: `admin@smartbook.local`
- Password: `admin123`

**Change these immediately in production.**

## Production Deployment

```bash
# Set environment
export FLASK_ENV=production

# Gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 "run:app"

# Nginx reverse proxy to port 5000
# Enable SSL with Let's Encrypt (certbot)
```
