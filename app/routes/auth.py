from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models.user import User
from app.forms import LoginForm, ChangePasswordForm

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return _home_for(current_user)
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower()).first()
        if user and user.is_active and user.password_hash and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            # Force password change on first login
            if user.must_change_password:
                flash('Please set a new password before continuing.', 'warning')
                return redirect(url_for('auth.change_password'))
            flash('Welcome back!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or _home_for(user, as_url=True))
        elif user and not user.is_active:
            flash('Your account has been deactivated. Contact the administrator.', 'danger')
        else:
            flash('Invalid email or password.', 'danger')
    return render_template('auth/login.html', form=form)


@auth_bp.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    """Forced first-login password change for newly created host accounts."""
    form = ChangePasswordForm()
    if form.validate_on_submit():
        current_user.set_password(form.new_password.data)
        current_user.must_change_password = False
        db.session.commit()
        flash('Password updated. Welcome to SmartBook!', 'success')
        return redirect(_home_for(current_user, as_url=True))
    return render_template('auth/change_password.html', form=form)


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('main.index'))


# ── Helpers ──────────────────────────────────────────────────────────────────

def _home_for(user, as_url=False):
    """Return redirect response or URL string for a user's home page."""
    target = url_for('admin.overview') if user.is_admin() else url_for('dashboard.overview')
    return target if as_url else redirect(target)
