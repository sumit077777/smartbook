from flask import Blueprint, render_template
from app.models.user import User

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    hosts = User.query.filter_by(role='host', is_active=True).all()
    return render_template('index.html', hosts=hosts)
