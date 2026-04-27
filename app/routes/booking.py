from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from app import db
from app.models.user import User
from app.models.slot import Slot
from app.models.booking import Booking
from app.forms import BookingForm

booking_bp = Blueprint('booking', __name__)


@booking_bp.route('/book/<int:host_id>', methods=['GET'])
def book(host_id):
    host = User.query.filter_by(id=host_id, is_active=True).first_or_404()
    slots = (
        Slot.query
        .filter_by(host_id=host_id, status='available')
        .filter(Slot.start_time > datetime.now(timezone.utc).replace(tzinfo=None))
        .order_by(Slot.start_time)
        .all()
    )
    from itertools import groupby
    slots_by_date = {
        k: list(v)
        for k, v in groupby(slots, key=lambda s: s.start_time.date())
    }
    form = BookingForm()
    return render_template('book/book.html', host=host, slots_by_date=slots_by_date, form=form)


@booking_bp.route('/book/<int:host_id>/confirm', methods=['POST'])
def confirm_booking(host_id):
    host = User.query.filter_by(id=host_id, is_active=True).first_or_404()
    form = BookingForm()

    if not form.validate_on_submit():
        flash('Please fill in all required fields.', 'danger')
        return redirect(url_for('booking.book', host_id=host_id))

    slot_id = request.form.get('slot_id', type=int)
    if not slot_id:
        flash('Please select a time slot.', 'danger')
        return redirect(url_for('booking.book', host_id=host_id))

    # Acquire a DB-level row lock before any availability check to prevent race conditions.
    slot = (
        Slot.query
        .with_for_update()
        .filter_by(id=slot_id, host_id=host_id)
        .first_or_404()
    )
    slot.unlock_if_expired()

    # Check daily booking limit
    day_start = slot.start_time.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start + timedelta(days=1)
    day_count = (
        Booking.query
        .join(Slot)
        .filter(
            Slot.host_id == host_id,
            Booking.status == 'confirmed',
            Slot.start_time >= day_start,
            Slot.start_time < day_end,
        )
        .count()
    )
    if day_count >= host.max_bookings_per_day:
        flash('This host has reached their daily booking limit. Please choose another day.', 'warning')
        return redirect(url_for('booking.book', host_id=host_id))

    if not slot.is_available():
        flash('This slot was just booked. Please choose another.', 'warning')
        return redirect(url_for('booking.book', host_id=host_id))

    slot.lock()
    db.session.flush()

    from app.services.booking_service import execute_booking
    booking = execute_booking(
        slot=slot,
        host=host,
        customer_name=form.name.data,
        customer_email=form.email.data,
        customer_phone=form.phone.data,
        notes=form.notes.data,
    )
    db.session.commit()

    from app.services.email_service import finalize_booking_task
    finalize_booking_task.delay(booking.id)

    flash('Booking confirmed! Check your email for details.', 'success')
    return redirect(url_for('booking.booking_detail', booking_id=booking.id, token=booking.magic_token))


@booking_bp.route('/booking/<int:booking_id>')
def booking_detail(booking_id):
    token = request.args.get('token')
    booking = db.session.get(Booking, booking_id)
    if booking is None:
        abort(404)
    if booking.magic_token != token:
        abort(403)
    return render_template('book/confirmation.html', booking=booking)


@booking_bp.route('/booking/<int:booking_id>/cancel', methods=['POST'])
def cancel_booking(booking_id):
    token = request.form.get('token') or request.args.get('token')
    booking = db.session.get(Booking, booking_id)
    if booking is None:
        abort(404)
    if booking.magic_token != token:
        abort(403)

    if booking.status != 'confirmed':
        flash('This booking cannot be cancelled.', 'warning')
        return redirect(url_for('booking.booking_detail', booking_id=booking_id, token=token))

    booking.status = 'cancelled'
    booking.cancelled_at = datetime.now(timezone.utc).replace(tzinfo=None)
    booking.slot.status = 'available'
    db.session.commit()

    from app.services.email_service import send_cancellation_email_task
    send_cancellation_email_task.delay(booking.id)

    flash('Booking cancelled successfully.', 'info')
    return redirect(url_for('booking.booking_detail', booking_id=booking_id, token=token))
