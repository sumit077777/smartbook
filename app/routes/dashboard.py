import os
from datetime import datetime, timezone, timedelta
from flask import (
    Blueprint, render_template, redirect, url_for, flash,
    request, send_from_directory, current_app, abort
)
from flask_login import login_required, current_user
from app import db
from app.models.slot import Slot
from app.models.booking import Booking
from app.models.invoice import Invoice
from app.models.notification import Notification
from app.forms import AvailabilityForm, SettingsForm

dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.before_request
@login_required
def enforce_password_change():
    """Redirect hosts with a temporary password to the change-password page."""
    if current_user.is_authenticated and current_user.must_change_password:
        return redirect(url_for('auth.change_password'))


def mark_notifications_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
    db.session.commit()


@dashboard_bp.route('/')
@login_required
def overview():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)

    today_bookings = (
        Booking.query
        .join(Slot)
        .filter(
            Booking.host_id == current_user.id,
            Booking.status == 'confirmed',
            Slot.start_time.between(today_start, today_end),
        )
        .all()
    )
    upcoming = (
        Booking.query
        .join(Slot)
        .filter(
            Booking.host_id == current_user.id,
            Booking.status == 'confirmed',
            Slot.start_time > now,
        )
        .order_by(Slot.start_time)
        .limit(5)
        .all()
    )
    pending_invoices = Invoice.query.join(Booking).filter(
        Booking.host_id == current_user.id,
        Invoice.status.in_(['generated', 'sent']),
    ).count()

    total_revenue = db.session.query(
        db.func.sum(Invoice.total)
    ).join(Booking).filter(
        Booking.host_id == current_user.id,
        Invoice.status == 'paid',
    ).scalar() or 0

    unread_count = Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).count()

    notifications = (
        Notification.query
        .filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(10)
        .all()
    )
    mark_notifications_read()

    return render_template(
        'dashboard/overview.html',
        today_bookings=today_bookings,
        upcoming=upcoming,
        pending_invoices=pending_invoices,
        total_revenue=total_revenue,
        unread_count=unread_count,
        notifications=notifications,
    )


@dashboard_bp.route('/slots', methods=['GET', 'POST'])
@login_required
def slots():
    form = AvailabilityForm()
    if form.validate_on_submit():
        created = _generate_availability_slots(form)
        if created:
            db.session.commit()
            flash(f'{created} slot(s) generated successfully.', 'success')
        else:
            flash('No slots could be generated — the window may be too short for the chosen duration.', 'warning')
        return redirect(url_for('dashboard.slots'))

    # Group upcoming slots by date for display
    upcoming = (
        Slot.query
        .filter_by(host_id=current_user.id)
        .filter(Slot.start_time >= datetime.now(timezone.utc).replace(tzinfo=None))
        .order_by(Slot.start_time)
        .all()
    )
    from itertools import groupby
    slots_by_date = {
        k: list(v)
        for k, v in groupby(upcoming, key=lambda s: s.start_time.date())
    }
    return render_template('dashboard/slots.html', slots_by_date=slots_by_date, form=form)


def _generate_availability_slots(form):
    """Generate Slot rows from the availability window and add them to the session."""
    from datetime import time as dtime
    date_val = form.date.data
    duration_min = int(form.slot_duration.data)
    buffer_min = current_user.buffer_minutes or 0
    is_recurring = form.is_recurring.data
    recurrence_type = form.recurrence_type.data if is_recurring else None
    recurrence_end = form.recurrence_end.data if is_recurring else None

    try:
        sh, sm = (int(x) for x in form.window_start.data.split(':'))
        eh, em = (int(x) for x in form.window_end.data.split(':'))
    except ValueError:
        return 0

    step = timedelta(minutes=duration_min + buffer_min)
    count = 0

    def _add_slots_for_date(d):
        nonlocal count
        win_start = datetime.combine(d, dtime(sh, sm))
        win_end = datetime.combine(d, dtime(eh, em))
        cur = win_start
        while cur + timedelta(minutes=duration_min) <= win_end:
            db.session.add(Slot(
                host_id=current_user.id,
                start_time=cur,
                end_time=cur + timedelta(minutes=duration_min),
                is_recurring=is_recurring,
                recurrence_type=recurrence_type,
                status='available',
            ))
            cur += step
            count += 1

    _add_slots_for_date(date_val)

    if is_recurring and recurrence_type and recurrence_end:
        delta = timedelta(days=1) if recurrence_type == 'daily' else timedelta(weeks=1)
        next_date = date_val + delta
        while next_date <= recurrence_end:
            _add_slots_for_date(next_date)
            next_date += delta

    return count


@dashboard_bp.route('/slots/<int:slot_id>/delete', methods=['POST'])
@login_required
def delete_slot(slot_id):
    slot = Slot.query.filter_by(id=slot_id, host_id=current_user.id).first_or_404()
    if slot.status == 'booked':
        flash('Cannot delete a booked slot.', 'warning')
    else:
        db.session.delete(slot)
        db.session.commit()
        flash('Slot deleted.', 'info')
    return redirect(url_for('dashboard.slots'))


@dashboard_bp.route('/slots/clear-day', methods=['POST'])
@login_required
def clear_day_slots():
    from datetime import date as date_type
    raw = request.form.get('date', '')
    try:
        target_date = date_type.fromisoformat(raw)
    except ValueError:
        flash('Invalid date.', 'danger')
        return redirect(url_for('dashboard.slots'))

    day_start = datetime.combine(target_date, datetime.min.time())
    day_end = day_start + timedelta(days=1)

    deleted = (
        Slot.query
        .filter(
            Slot.host_id == current_user.id,
            Slot.start_time >= day_start,
            Slot.start_time < day_end,
            Slot.status != 'booked',
        )
        .all()
    )
    for slot in deleted:
        db.session.delete(slot)
    db.session.commit()
    flash(f'Cleared {len(deleted)} slot(s) for {target_date.strftime("%B %d, %Y")}.', 'info')
    return redirect(url_for('dashboard.slots'))


@dashboard_bp.route('/slots/<int:slot_id>/toggle-block', methods=['POST'])
@login_required
def toggle_block_slot(slot_id):
    slot = Slot.query.filter_by(id=slot_id, host_id=current_user.id).first_or_404()
    if slot.status == 'booked':
        flash('Cannot block a booked slot.', 'warning')
    elif slot.status == 'blocked':
        slot.status = 'available'
        db.session.commit()
        flash('Slot is now available for booking.', 'success')
    else:
        slot.status = 'blocked'
        db.session.commit()
        flash('Slot blocked — customers cannot book it.', 'info')
    return redirect(url_for('dashboard.slots'))


@dashboard_bp.route('/bookings')
@login_required
def bookings():
    status = request.args.get('status', '')
    page = request.args.get('page', 1, type=int)
    query = Booking.query.filter_by(host_id=current_user.id)
    if status:
        query = query.filter_by(status=status)
    bookings_q = (
        query
        .join(Slot)
        .order_by(Slot.start_time.desc())
        .paginate(page=page, per_page=20)
    )
    return render_template('dashboard/bookings.html', bookings=bookings_q, status=status)


@dashboard_bp.route('/bookings/<int:booking_id>')
@login_required
def booking_detail(booking_id):
    booking = Booking.query.filter_by(id=booking_id, host_id=current_user.id).first_or_404()
    return render_template('dashboard/booking_detail.html', booking=booking)


@dashboard_bp.route('/bookings/<int:booking_id>/create-zoom', methods=['POST'])
@login_required
def create_zoom_for_booking(booking_id):
    booking = Booking.query.filter_by(id=booking_id, host_id=current_user.id).first_or_404()

    if booking.status != 'confirmed':
        flash('Can only create a Zoom meeting for confirmed bookings.', 'warning')
        return redirect(url_for('dashboard.booking_detail', booking_id=booking_id))

    if not current_user.zoom_access_token:
        flash('Connect your Zoom account in Settings first.', 'warning')
        return redirect(url_for('dashboard.settings'))

    from app.services.zoom_service import create_zoom_meeting
    try:
        result = create_zoom_meeting(
            host_user=current_user,
            topic=f'{current_user.name} x {booking.customer_name}',
            start_time=booking.slot.start_time,
            duration_minutes=booking.slot.duration_minutes,
        )
        if result:
            booking.zoom_link = result['join_url']
            booking.zoom_meeting_id = result['meeting_id']
            booking.zoom_password = result['password']
            db.session.commit()
            flash('Zoom meeting created successfully.', 'success')
        else:
            flash('Zoom API returned no result. Check your Zoom credentials in Settings.', 'danger')
    except Exception as e:
        current_app.logger.exception('Zoom meeting creation failed')
        flash(f'Zoom error: {str(e)}', 'danger')

    return redirect(url_for('dashboard.booking_detail', booking_id=booking_id))


@dashboard_bp.route('/bookings/<int:booking_id>/send-meeting-link', methods=['POST'])
@login_required
def send_meeting_link(booking_id):
    booking = Booking.query.filter_by(id=booking_id, host_id=current_user.id).first_or_404()
    if not booking.zoom_link:
        flash('No Zoom link available for this booking yet.', 'warning')
        return redirect(url_for('dashboard.booking_detail', booking_id=booking_id))

    from flask_mail import Message
    from app import mail
    from flask import render_template as _rt
    try:
        msg = Message(
            subject=f'Your Zoom Meeting Link — {booking.slot.start_time.strftime("%B %d, %Y")}',
            recipients=[booking.customer_email],
            html=_rt('emails/meeting_link.html', booking=booking),
        )
        mail.send(msg)
        flash(f'Meeting link sent to {booking.customer_email}.', 'success')
    except Exception as e:
        current_app.logger.exception('Failed to send meeting link email')
        flash('Failed to send email. Check your mail settings.', 'danger')
    return redirect(url_for('dashboard.booking_detail', booking_id=booking_id))


@dashboard_bp.route('/bookings/<int:booking_id>/cancel', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    booking = Booking.query.filter_by(id=booking_id, host_id=current_user.id).first_or_404()
    if booking.status != 'confirmed':
        flash('Booking cannot be cancelled.', 'warning')
        return redirect(url_for('dashboard.booking_detail', booking_id=booking_id))

    booking.status = 'cancelled'
    booking.cancelled_at = datetime.now(timezone.utc).replace(tzinfo=None)
    booking.cancel_reason = request.form.get('reason', '')
    booking.slot.status = 'available'
    db.session.commit()

    from app.services.email_service import send_cancellation_email_task
    send_cancellation_email_task.delay(booking.id)
    flash('Booking cancelled.', 'info')
    return redirect(url_for('dashboard.bookings'))


@dashboard_bp.route('/invoices')
@login_required
def invoices():
    status = request.args.get('status', '')
    page = request.args.get('page', 1, type=int)
    query = Invoice.query.join(Booking).filter(Booking.host_id == current_user.id)
    if status:
        query = query.filter(Invoice.status == status)
    invoices_q = query.order_by(Invoice.issued_at.desc()).paginate(page=page, per_page=20)
    return render_template('dashboard/invoices.html', invoices=invoices_q, status=status)


@dashboard_bp.route('/invoices/<int:invoice_id>/mark-paid', methods=['POST'])
@login_required
def mark_invoice_paid(invoice_id):
    invoice = (
        Invoice.query
        .join(Booking)
        .filter(Invoice.id == invoice_id, Booking.host_id == current_user.id)
        .first_or_404()
    )
    invoice.status = 'paid'
    invoice.paid_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.commit()
    flash('Invoice marked as paid.', 'success')
    return redirect(url_for('dashboard.invoices'))


@dashboard_bp.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    form = SettingsForm(obj=current_user)
    if form.validate_on_submit():
        current_user.name = form.name.data
        current_user.timezone = form.timezone.data
        current_user.bio = form.bio.data
        current_user.service_name = form.service_name.data
        current_user.service_price = form.service_price.data
        current_user.service_duration = form.service_duration.data
        current_user.max_bookings_per_day = form.max_bookings_per_day.data
        current_user.buffer_minutes = form.buffer_minutes.data
        current_user.invoice_prefix = form.invoice_prefix.data
        current_user.brand_color = form.brand_color.data
        current_user.email_footer = form.email_footer.data

        if form.new_password.data:
            current_user.set_password(form.new_password.data)

        # Handle logo upload
        if form.logo.data:
            logo_file = form.logo.data
            ext = os.path.splitext(logo_file.filename)[1].lower()
            filename = f'logo_{current_user.id}{ext}'
            upload_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
            logo_file.save(upload_path)
            from flask import url_for as _url_for
            current_user.logo_url = _url_for('static', filename=f'uploads/{filename}')

        db.session.commit()
        flash('Settings saved.', 'success')
        return redirect(url_for('dashboard.settings'))
    return render_template('dashboard/settings.html', form=form)


@dashboard_bp.route('/zoom/connect')
@login_required
def zoom_connect():
    from app.services.zoom_service import get_zoom_auth_url
    return redirect(get_zoom_auth_url())


@dashboard_bp.route('/zoom/callback')
@login_required
def zoom_callback():
    code = request.args.get('code')
    if not code:
        flash('Zoom authorization failed.', 'danger')
        return redirect(url_for('dashboard.settings'))

    from app.services.zoom_service import exchange_code_for_token
    try:
        token_data = exchange_code_for_token(code)
        current_user.zoom_access_token = token_data['access_token']
        current_user.zoom_refresh_token = token_data['refresh_token']
        current_user.zoom_token_expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=token_data['expires_in'])
        db.session.commit()
        flash('Zoom account connected successfully!', 'success')
    except Exception as e:
        flash(f'Failed to connect Zoom: {str(e)}', 'danger')
    return redirect(url_for('dashboard.settings'))


@dashboard_bp.route('/zoom/disconnect', methods=['POST'])
@login_required
def zoom_disconnect():
    current_user.zoom_access_token = None
    current_user.zoom_refresh_token = None
    current_user.zoom_token_expiry = None
    current_user.zoom_user_id = None
    db.session.commit()
    flash('Zoom account disconnected.', 'info')
    return redirect(url_for('dashboard.settings'))


@dashboard_bp.route('/calendar')
@login_required
def calendar():
    return render_template('dashboard/calendar.html')


# Invoice PDF download (accessible by host)
@dashboard_bp.route('/invoices/<int:invoice_id>/pdf')
@login_required
def download_invoice(invoice_id):
    invoice = (
        Invoice.query
        .join(Booking)
        .filter(Invoice.id == invoice_id, Booking.host_id == current_user.id)
        .first_or_404()
    )
    if not invoice.pdf_path:
        abort(404)
    folder = current_app.config['INVOICE_FOLDER']
    filename = os.path.basename(invoice.pdf_path)
    return send_from_directory(folder, filename, as_attachment=True)
