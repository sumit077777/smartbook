from datetime import datetime, timezone, timedelta
from flask import Blueprint, jsonify, request, abort
from app import db, csrf, limiter
from app.models.user import User
from app.models.slot import Slot
from app.models.booking import Booking
from app.models.notification import Notification

api_bp = Blueprint('api', __name__)


@api_bp.route('/slots/<int:host_id>', methods=['GET'])
def available_slots(host_id):
    User.query.filter_by(id=host_id, is_active=True).first_or_404()
    slots = (
        Slot.query
        .filter_by(host_id=host_id, status='available')
        .filter(Slot.start_time > datetime.now(timezone.utc).replace(tzinfo=None))
        .order_by(Slot.start_time)
        .all()
    )
    return jsonify([
        {
            'id': s.id,
            'start_time': s.start_time.isoformat(),
            'end_time': s.end_time.isoformat(),
            'duration_minutes': s.duration_minutes,
        }
        for s in slots
    ])


@api_bp.route('/booking', methods=['POST'])
@csrf.exempt
@limiter.limit('10 per minute')
def create_booking():
    data = request.get_json(force=True)
    required = ['slot_id', 'customer_name', 'customer_email']
    if not all(k in data for k in required):
        return jsonify({'error': 'Missing required fields'}), 400

    # Acquire a DB-level row lock before any availability check to prevent race conditions.
    slot = (
        Slot.query
        .with_for_update()
        .filter_by(id=data['slot_id'])
        .first()
    )
    if not slot:
        return jsonify({'error': 'Slot not found'}), 404

    slot.unlock_if_expired()
    if not slot.is_available():
        return jsonify({'error': 'Slot not available'}), 409

    host = db.session.get(User, slot.host_id)
    if not host:
        return jsonify({'error': 'Host not found'}), 404

    # Check daily booking limit (mirrors the web booking route)
    day_start = slot.start_time.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start + timedelta(days=1)
    day_count = (
        Booking.query
        .join(Slot)
        .filter(
            Slot.host_id == slot.host_id,
            Booking.status == 'confirmed',
            Slot.start_time >= day_start,
            Slot.start_time < day_end,
        )
        .count()
    )
    if day_count >= host.max_bookings_per_day:
        return jsonify({'error': 'Host has reached their daily booking limit'}), 409

    slot.lock()
    db.session.flush()

    from app.services.booking_service import execute_booking
    booking = execute_booking(
        slot=slot,
        host=host,
        customer_name=data['customer_name'],
        customer_email=data['customer_email'],
        customer_phone=data.get('customer_phone'),
        notes=data.get('notes'),
    )
    db.session.commit()

    from app.services.email_service import finalize_booking_task
    finalize_booking_task.delay(booking.id)

    return jsonify({
        'booking_id': booking.id,
        'magic_token': booking.magic_token,
        'zoom_link': booking.zoom_link,
        'status': booking.status,
    }), 201


@api_bp.route('/notifications', methods=['GET'])
def notifications():
    from flask_login import current_user
    if not current_user.is_authenticated:
        return jsonify({'error': 'Unauthorized'}), 401
    notifs = (
        Notification.query
        .filter_by(user_id=current_user.id, is_read=False)
        .order_by(Notification.created_at.desc())
        .limit(20)
        .all()
    )
    return jsonify([
        {
            'id': n.id,
            'message': n.message,
            'type': n.type,
            'created_at': n.created_at.isoformat(),
        }
        for n in notifs
    ])


@api_bp.route('/calendar-events/<int:host_id>', methods=['GET'])
def calendar_events(host_id):
    from flask_login import current_user
    if not current_user.is_authenticated or current_user.id != host_id:
        abort(403)

    bookings = (
        Booking.query
        .join(Slot)
        .filter(Booking.host_id == host_id, Booking.status == 'confirmed')
        .all()
    )
    events = []
    for b in bookings:
        events.append({
            'id': b.id,
            'title': f'{b.customer_name}',
            'start': b.slot.start_time.isoformat(),
            'end': b.slot.end_time.isoformat(),
            'url': f'/dashboard/bookings/{b.id}',
            'color': '#3B82F6',
        })

    slots = (
        Slot.query
        .filter_by(host_id=host_id, status='available')
        .filter(Slot.start_time > datetime.now(timezone.utc).replace(tzinfo=None))
        .all()
    )
    for s in slots:
        events.append({
            'id': f'slot-{s.id}',
            'title': 'Available',
            'start': s.start_time.isoformat(),
            'end': s.end_time.isoformat(),
            'color': '#10B981',
            'display': 'background',
        })
    return jsonify(events)
