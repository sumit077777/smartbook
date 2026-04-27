web: gunicorn "app:create_app()" --workers 2 --bind 0.0.0.0:$PORT --timeout 120
worker: celery -A celery_worker.celery worker --loglevel=info --concurrency 2
