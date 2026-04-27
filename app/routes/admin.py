import os
from functools import wraps
from flask import (
    Blueprint, render_template, redirect, url_for, flash,
    request, abort, session
)
from flask_login import login_required, current_user
from app import db
from app.models.user import User
from app.models.slot import Slot
from app.models.booking import Booking
from app.models.invoice import Invoice
from app.forms import HostCreateForm, HostEditForm, AdminProfileForm

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


def admin_required(f):
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        if not current_user.is_admin():
            abort(403)
        return f(*args, **kwargs)
    return decorated


# ── Overview ─────────────────────────────────────────────────────────────────

@admin_bp.route('/')
@admin_required
def overview():
    total_hosts = User.query.filter_by(role='host').count()
    active_hosts = User.query.filter_by(role='host', is_active=True).count()
    total_bookings = Booking.query.count()
    confirmed_bookings = Booking.query.filter_by(status='confirmed').count()
    cancelled_bookings = Booking.query.filter_by(status='cancelled').count()

    total_revenue = db.session.query(
        db.func.coalesce(db.func.sum(Invoice.total), 0)
    ).filter_by(status='paid').scalar()

    pending_revenue = db.session.query(
        db.func.coalesce(db.func.sum(Invoice.total), 0)
    ).filter(Invoice.status.in_(['generated', 'sent'])).scalar()

    recent_bookings = (
        Booking.query
        .join(Slot)
        .order_by(Booking.created_at.desc())
        .limit(10)
        .all()
    )

    from sqlalchemy import func
    top_hosts = (
        db.session.query(User, func.count(Booking.id).label('booking_count'))
        .outerjoin(Booking, Booking.host_id == User.id)
        .filter(User.role == 'host')
        .group_by(User.id)
        .order_by(func.count(Booking.id).desc())
        .limit(5)
        .all()
    )

    return render_template(
        'admin/overview.html',
        total_hosts=total_hosts,
        active_hosts=active_hosts,
        total_bookings=total_bookings,
        confirmed_bookings=confirmed_bookings,
        cancelled_bookings=cancelled_bookings,
        total_revenue=total_revenue,
        pending_revenue=pending_revenue,
        recent_bookings=recent_bookings,
        top_hosts=top_hosts,
    )


# ── Host management ───────────────────────────────────────────────────────────

@admin_bp.route('/hosts')
@admin_required
def hosts():
    search = request.args.get('q', '').strip()
    status = request.args.get('status', '')
    page = request.args.get('page', 1, type=int)

    query = User.query.filter_by(role='host')
    if search:
        query = query.filter(
            db.or_(
                User.name.ilike(f'%{search}%'),
                User.email.ilike(f'%{search}%'),
                User.service_name.ilike(f'%{search}%'),
            )
        )
    if status == 'active':
        query = query.filter_by(is_active=True)
    elif status == 'inactive':
        query = query.filter_by(is_active=False)
    elif status == 'pending':
        query = query.filter_by(must_change_password=True)

    hosts_q = query.order_by(User.created_at.desc()).paginate(page=page, per_page=20)
    return render_template('admin/hosts.html', hosts=hosts_q, search=search, status=status)


@admin_bp.route('/hosts/new', methods=['GET', 'POST'])
@admin_required
def create_host():
    form = HostCreateForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data.lower()).first():
            flash('A user with that email already exists.', 'warning')
            return render_template('admin/create_host.html', form=form)

        temp_password = form.temp_password.data
        host = User(
            name=form.name.data,
            email=form.email.data.lower(),
            role='host',
            service_name=form.service_name.data or None,
            is_active=True,
            must_change_password=True,
        )
        host.set_password(temp_password)
        db.session.add(host)
        db.session.commit()

        # Store credentials in session so the next page can display them once
        session['new_host_creds'] = {
            'name': host.name,
            'email': host.email,
            'password': temp_password,
            'host_id': host.id,
        }
        return redirect(url_for('admin.host_created'))

    return render_template('admin/create_host.html', form=form)


@admin_bp.route('/hosts/created')
@admin_required
def host_created():
    """One-time credentials display after creating a host. Shown once then cleared."""
    creds = session.pop('new_host_creds', None)
    if not creds:
        return redirect(url_for('admin.hosts'))
    return render_template('admin/host_created.html', creds=creds)


@admin_bp.route('/hosts/<int:host_id>')
@admin_required
def host_detail(host_id):
    host = User.query.filter_by(id=host_id, role='host').first_or_404()

    bookings = (
        Booking.query
        .filter_by(host_id=host_id)
        .join(Slot)
        .order_by(Slot.start_time.desc())
        .limit(10)
        .all()
    )
    invoices = (
        Invoice.query
        .join(Booking)
        .filter(Booking.host_id == host_id)
        .order_by(Invoice.issued_at.desc())
        .limit(10)
        .all()
    )
    total_bookings = Booking.query.filter_by(host_id=host_id).count()
    confirmed = Booking.query.filter_by(host_id=host_id, status='confirmed').count()
    revenue = db.session.query(
        db.func.coalesce(db.func.sum(Invoice.total), 0)
    ).join(Booking).filter(Booking.host_id == host_id, Invoice.status == 'paid').scalar()

    return render_template(
        'admin/host_detail.html',
        host=host,
        bookings=bookings,
        invoices=invoices,
        total_bookings=total_bookings,
        confirmed=confirmed,
        revenue=revenue,
    )


@admin_bp.route('/hosts/<int:host_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_host(host_id):
    host = User.query.filter_by(id=host_id, role='host').first_or_404()
    form = HostEditForm(obj=host)

    if form.validate_on_submit():
        new_email = form.email.data.lower()
        if new_email != host.email and User.query.filter_by(email=new_email).first():
            flash('That email is already in use by another account.', 'warning')
            return render_template('admin/edit_host.html', form=form, host=host)

        host.name = form.name.data
        host.email = new_email
        host.timezone = form.timezone.data
        host.bio = form.bio.data
        host.service_name = form.service_name.data
        host.service_price = form.service_price.data
        host.service_duration = form.service_duration.data
        host.max_bookings_per_day = form.max_bookings_per_day.data
        host.buffer_minutes = form.buffer_minutes.data
        host.invoice_prefix = form.invoice_prefix.data
        host.brand_color = form.brand_color.data
        host.email_footer = form.email_footer.data
        host.is_active = form.is_active.data
        db.session.commit()
        flash(f'{host.name}\'s profile updated.', 'success')
        return redirect(url_for('admin.host_detail', host_id=host.id))

    return render_template('admin/edit_host.html', form=form, host=host)


@admin_bp.route('/hosts/<int:host_id>/toggle-active', methods=['POST'])
@admin_required
def toggle_host_active(host_id):
    host = User.query.filter_by(id=host_id, role='host').first_or_404()
    host.is_active = not host.is_active
    db.session.commit()
    state = 'activated' if host.is_active else 'deactivated'
    flash(f'{host.name} has been {state}.', 'success')
    return redirect(url_for('admin.host_detail', host_id=host_id))


@admin_bp.route('/hosts/<int:host_id>/reset-password', methods=['POST'])
@admin_required
def reset_host_password(host_id):
    host = User.query.filter_by(id=host_id, role='host').first_or_404()
    new_password = request.form.get('new_password', '').strip()
    if len(new_password) < 8:
        flash('Password must be at least 8 characters.', 'danger')
        return redirect(url_for('admin.host_detail', host_id=host_id))
    host.set_password(new_password)
    host.must_change_password = True  # Force them to change it on next login
    db.session.commit()
    flash(
        f'Password reset for {host.name}. They will be required to set a new password on next login.',
        'success',
    )
    return redirect(url_for('admin.host_detail', host_id=host_id))


@admin_bp.route('/hosts/<int:host_id>/delete', methods=['POST'])
@admin_required
def delete_host(host_id):
    host = User.query.filter_by(id=host_id, role='host').first_or_404()
    booking_count = Booking.query.filter_by(host_id=host_id).count()
    if booking_count > 0:
        flash(
            f'Cannot delete {host.name} — they have {booking_count} booking(s). '
            'Deactivate the account instead, or cancel all bookings first.',
            'danger',
        )
        return redirect(url_for('admin.host_detail', host_id=host_id))

    # No bookings — cascade='all, delete-orphan' on User.slots and User.notifications
    # handles child deletion automatically when the host is deleted.
    db.session.delete(host)
    db.session.commit()
    flash(f'Host account for {host.name} has been permanently deleted.', 'success')
    return redirect(url_for('admin.hosts'))


# ── All Bookings ──────────────────────────────────────────────────────────────

@admin_bp.route('/bookings')
@admin_required
def all_bookings():
    status = request.args.get('status', '')
    host_id = request.args.get('host_id', type=int)
    page = request.args.get('page', 1, type=int)

    query = Booking.query.join(Slot)
    if status:
        query = query.filter(Booking.status == status)
    if host_id:
        query = query.filter(Booking.host_id == host_id)

    bookings_q = query.order_by(Slot.start_time.desc()).paginate(page=page, per_page=25)
    all_hosts = User.query.filter_by(role='host').order_by(User.name).all()

    return render_template(
        'admin/bookings.html',
        bookings=bookings_q,
        status=status,
        host_id=host_id,
        all_hosts=all_hosts,
    )


# ── All Invoices ──────────────────────────────────────────────────────────────

@admin_bp.route('/invoices')
@admin_required
def all_invoices():
    status = request.args.get('status', '')
    host_id = request.args.get('host_id', type=int)
    page = request.args.get('page', 1, type=int)

    query = Invoice.query.join(Booking)
    if status:
        query = query.filter(Invoice.status == status)
    if host_id:
        query = query.filter(Booking.host_id == host_id)

    invoices_q = query.order_by(Invoice.issued_at.desc()).paginate(page=page, per_page=25)
    all_hosts = User.query.filter_by(role='host').order_by(User.name).all()

    return render_template(
        'admin/invoices.html',
        invoices=invoices_q,
        status=status,
        host_id=host_id,
        all_hosts=all_hosts,
    )


# ── Admin Profile ─────────────────────────────────────────────────────────────

@admin_bp.route('/profile', methods=['GET', 'POST'])
@admin_required
def profile():
    form = AdminProfileForm(obj=current_user)
    if form.validate_on_submit():
        new_email = form.email.data.lower()
        if new_email != current_user.email and User.query.filter_by(email=new_email).first():
            flash('That email is already in use.', 'warning')
            return render_template('admin/profile.html', form=form)

        current_user.name = form.name.data
        current_user.email = new_email
        current_user.timezone = form.timezone.data
        if form.new_password.data:
            current_user.set_password(form.new_password.data)
        db.session.commit()
        flash('Profile updated.', 'success')
        return redirect(url_for('admin.profile'))
    return render_template('admin/profile.html', form=form)
