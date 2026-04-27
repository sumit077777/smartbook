import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_mail import Mail
from flask_wtf.csrf import CSRFProtect
from flask_migrate import Migrate
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from celery import Celery

from config import config

db = SQLAlchemy()
login_manager = LoginManager()
mail = Mail()
csrf = CSRFProtect()
migrate = Migrate()
limiter = Limiter(key_func=get_remote_address)
celery = Celery()


def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])

    # Ensure required folders exist
    os.makedirs(app.config.get('UPLOAD_FOLDER', 'uploads'), exist_ok=True)
    os.makedirs(app.config.get('INVOICE_FOLDER', 'invoices'), exist_ok=True)

    # Init extensions
    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)

    # Configure Celery
    celery.conf.update(
        broker_url=app.config['CELERY_BROKER_URL'],
        result_backend=app.config['CELERY_RESULT_BACKEND'],
        task_always_eager=app.config.get('CELERY_TASK_ALWAYS_EAGER', False),
        task_eager_propagates=app.config.get('CELERY_TASK_ALWAYS_EAGER', False),
        beat_schedule={
            'send-reminders-hourly': {
                'task': 'app.services.email_service.scan_and_send_reminders',
                'schedule': 3600.0,
            },
        },
    )

    class ContextTask(celery.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)

    celery.Task = ContextTask

    # Login manager config
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'warning'

    # Register blueprints
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.booking import booking_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.api import api_bp
    from app.routes.invoice import invoice_bp
    from app.routes.admin import admin_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(booking_bp)
    app.register_blueprint(dashboard_bp, url_prefix='/dashboard')
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(invoice_bp)
    app.register_blueprint(admin_bp)

    # CLI: flask create-admin
    @app.cli.command('create-admin')
    def create_admin():
        """Interactively create an admin account."""
        import click
        from app.models.user import User as _User

        name = click.prompt('Admin name')
        email = click.prompt('Admin email').lower()
        password = click.prompt('Password', hide_input=True, confirmation_prompt=True)

        if _User.query.filter_by(role='admin').first():
            click.echo('Error: an admin account already exists. Only one admin is allowed.')
            return
        if _User.query.filter_by(email=email).first():
            click.echo(f'Error: a user with email {email!r} already exists.')
            return
        admin = _User(name=name, email=email, role='admin', is_active=True)
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f'Admin account created: {email}')

    @app.cli.command('reset-admin')
    def reset_admin():
        """Reset the admin account email and password (recovery command)."""
        import click
        from app.models.user import User as _User

        admin = _User.query.filter_by(role='admin').first()
        if not admin:
            click.echo('No admin account found. Run: flask create-admin')
            return

        click.echo(f'Current admin: {admin.email}')
        new_email = click.prompt('New email (press Enter to keep current)', default=admin.email).lower()
        new_password = click.prompt('New password', hide_input=True, confirmation_prompt=True)

        if new_email != admin.email and _User.query.filter_by(email=new_email).first():
            click.echo(f'Error: email {new_email!r} is already in use.')
            return

        admin.email = new_email
        admin.set_password(new_password)
        db.session.commit()
        click.echo(f'Admin credentials updated. Login with: {admin.email}')

    # User loader
    from app.models.user import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # Error handlers
    @app.errorhandler(404)
    def not_found(e):
        from flask import render_template
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def server_error(e):
        from flask import render_template
        return render_template('errors/500.html'), 500

    return app
