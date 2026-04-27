"""
Celery worker entry point.

Start worker:
    celery -A celery_worker.celery worker --loglevel=info

Start beat scheduler:
    celery -A celery_worker.celery beat --loglevel=info
"""
import os
from app import create_app, celery

flask_app = create_app(os.environ.get('FLASK_ENV', 'development'))
flask_app.app_context().push()
