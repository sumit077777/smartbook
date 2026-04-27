import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    # Database
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        'DATABASE_URL', 'postgresql+psycopg://postgres:postgres@localhost:5432/smartbook'
    )

    # Redis / Celery
    REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    CELERY_BROKER_URL = REDIS_URL
    CELERY_RESULT_BACKEND = REDIS_URL

    # Email
    MAIL_SERVER = os.environ.get('MAIL_SERVER', 'localhost')
    MAIL_PORT = int(os.environ.get('MAIL_PORT', 587))
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'true').lower() == 'true'
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER', 'noreply@smartbook.app')

    # Zoom Server-to-Server OAuth
    ZOOM_ACCOUNT_ID = os.environ.get('ZOOM_ACCOUNT_ID', '')
    ZOOM_CLIENT_ID = os.environ.get('ZOOM_CLIENT_ID', '')
    ZOOM_CLIENT_SECRET = os.environ.get('ZOOM_CLIENT_SECRET', '')
    ZOOM_REDIRECT_URI = os.environ.get('ZOOM_REDIRECT_URI', 'http://localhost:5000/dashboard/zoom/callback')

    # App
    APP_BASE_URL = os.environ.get('APP_BASE_URL', 'http://localhost:5000')
    INVOICE_PREFIX = os.environ.get('INVOICE_PREFIX', 'INV')
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'app', 'static', 'uploads')
    INVOICE_FOLDER = os.path.join(os.path.dirname(__file__), 'app', 'static', 'invoices')
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5MB upload limit


class DevelopmentConfig(Config):
    DEBUG = True
    SESSION_COOKIE_SECURE = False
    RATELIMIT_STORAGE_URI = 'memory://'
    CELERY_TASK_ALWAYS_EAGER = True   # run tasks inline — no worker or Redis needed in dev


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    RATELIMIT_STORAGE_URI = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False
    CELERY_TASK_ALWAYS_EAGER = True
    RATELIMIT_STORAGE_URI = 'memory://'


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig,
}
