"""
SmartBook — Quick database setup script.
Run once after installing dependencies and configuring .env
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))

from app import create_app, db

app = create_app(os.environ.get('FLASK_ENV', 'development'))

with app.app_context():
    db.create_all()
    print("✓ Database tables created.")
    print("\nSmartBook is ready.")
    print("Create an admin account with: flask create-admin")
    print("Then run the app with: python run.py")
