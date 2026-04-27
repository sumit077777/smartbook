from app import db
from app.models.booking import Booking
from app.models.notification import Notification
from app.services import invoice_service


def execute_booking(slot, host, customer_name, customer_email, customer_phone=None, notes=None):
    """
    Create a Booking, Zoom meeting, Invoice, and host Notification for an already-locked slot.

    Caller must:
      1. Acquire the slot with .with_for_update() to hold a DB row-lock.
      2. Call slot.lock() + db.session.flush() before calling this.
      3. Call db.session.commit() after this returns.
      4. Dispatch send_booking_confirmation_task.delay(booking.id) after commit.

    Returns the created Booking (not yet committed).
    """
    booking = Booking(
        slot_id=slot.id,
        host_id=host.id,
        customer_name=customer_name,
        customer_email=customer_email.lower(),
        customer_phone=customer_phone,
        notes=notes,
        status='confirmed',
    )
    booking.generate_magic_token()
    db.session.add(booking)
    db.session.flush()

    # Zoom meeting and invoice PDF are created by a background Celery task after
    # commit so the customer is not blocked waiting for external API calls.
    invoice_service.create_invoice(booking)

    slot.status = 'booked'

    notif = Notification(
        user_id=host.id,
        booking_id=booking.id,
        message=(
            f'New booking from {booking.customer_name} on '
            f'{slot.start_time.strftime("%b %d, %Y at %I:%M %p")}'
        ),
        type='success',
    )
    db.session.add(notif)

    return booking
