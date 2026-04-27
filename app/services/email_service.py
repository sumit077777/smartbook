import os
from datetime import datetime, timezone
from flask import current_app, render_template
from flask_mail import Message
from app import mail, celery
from app.models.email_log import EmailLog
from app import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def log_email(booking_id, recipient, subject, email_type, status, error_msg=None):
    log = EmailLog(
        booking_id=booking_id,
        recipient=recipient,
        subject=subject,
        email_type=email_type,
        status=status,
        attempts=1,
        sent_at=_utcnow() if status == 'sent' else None,
        error_msg=error_msg,
    )
    db.session.add(log)
    db.session.commit()
    return log


@celery.task(bind=True, max_retries=3, default_retry_delay=60)
def finalize_booking_task(self, booking_id):
    """
    Background task dispatched immediately after booking commit.
    Handles the slow steps so the customer is not kept waiting:
      1. Create Zoom meeting (external API call)
      2. Generate invoice PDF (ReportLab)
      3. Send confirmation emails
    """
    from app.models.booking import Booking
    try:
        booking = db.session.get(Booking, booking_id)
        if not booking:
            return

        # 1. Zoom meeting — ValueError means a 4xx (bad credentials/scopes); don't retry
        from app.services.zoom_service import create_zoom_meeting
        try:
            zoom_result = create_zoom_meeting(
                host_user=booking.host,
                topic=f'{booking.host.name} x {booking.customer_name}',
                start_time=booking.slot.start_time,
                duration_minutes=booking.slot.duration_minutes,
            )
        except ValueError as zoom_err:
            # 4xx from Zoom API — permanent failure, log and continue without Zoom
            current_app.logger.error(
                'finalize_booking_task: Zoom 4xx for booking %s — %s. '
                'Fix your Zoom app scopes or credentials, then use Retry Zoom on the booking.',
                booking_id, zoom_err,
            )
            zoom_result = None

        if zoom_result:
            booking.zoom_link = zoom_result['join_url']
            booking.zoom_meeting_id = zoom_result['meeting_id']
            booking.zoom_password = zoom_result['password']
            db.session.commit()

        # 2. Invoice PDF
        if booking.invoice and not booking.invoice.pdf_path:
            from app.services.invoice_service import generate_invoice_pdf
            pdf_path = generate_invoice_pdf(booking.invoice, booking)
            booking.invoice.pdf_path = pdf_path
            db.session.commit()

        # 3. Emails — failures are logged but never crash the booking
        try:
            _send_customer_confirmation(booking)
            _send_host_notification(booking)
        except Exception as email_exc:
            current_app.logger.error(
                'finalize_booking_task: email failed for booking %s — %s. '
                'Check MAIL_SERVER / MAIL_USERNAME settings in .env.',
                booking_id, email_exc,
            )

    except Exception as exc:
        # Transient failures in Zoom 5xx or PDF generation — retry with backoff
        raise self.retry(exc=exc)


@celery.task(bind=True, max_retries=3, default_retry_delay=60)
def send_booking_confirmation_task(self, booking_id):
    from app.models.booking import Booking
    try:
        booking = db.session.get(Booking, booking_id)
        if not booking:
            return
        _send_customer_confirmation(booking)
        _send_host_notification(booking)
    except Exception as exc:
        raise self.retry(exc=exc)


@celery.task(bind=True, max_retries=3, default_retry_delay=60)
def send_cancellation_email_task(self, booking_id):
    from app.models.booking import Booking
    try:
        booking = db.session.get(Booking, booking_id)
        if not booking:
            return
        _send_cancellation(booking)
    except Exception as exc:
        raise self.retry(exc=exc)


@celery.task(bind=True, max_retries=3, default_retry_delay=60)
def send_reminder_email_task(self, booking_id):
    from app.models.booking import Booking
    try:
        booking = db.session.get(Booking, booking_id)
        if not booking:
            return
        _send_reminder(booking)
    except Exception as exc:
        raise self.retry(exc=exc)


def _send_customer_confirmation(booking):
    invoice = booking.invoice
    invoice_path = None
    if invoice and invoice.pdf_path:
        invoice_path = os.path.join(
            current_app.config['INVOICE_FOLDER'],
            os.path.basename(invoice.pdf_path),
        )

    subject = f'Booking Confirmed — {booking.slot.start_time.strftime("%B %d, %Y")}'
    html_body = render_template(
        'emails/booking_confirmation.html',
        booking=booking,
        invoice=invoice,
        base_url=current_app.config['APP_BASE_URL'],
    )

    msg = Message(
        subject=subject,
        recipients=[booking.customer_email],
        html=html_body,
    )

    if invoice_path and os.path.exists(invoice_path):
        with open(invoice_path, 'rb') as f:
            msg.attach(
                f'invoice_{invoice.invoice_number}.pdf',
                'application/pdf',
                f.read(),
            )

    try:
        mail.send(msg)
        log_email(booking.id, booking.customer_email, subject, 'confirmation', 'sent')
    except Exception as e:
        log_email(booking.id, booking.customer_email, subject, 'confirmation', 'failed', str(e))
        raise


def _send_host_notification(booking):
    host = booking.host
    subject = f'New Booking — {booking.customer_name} on {booking.slot.start_time.strftime("%B %d, %Y")}'
    html_body = render_template(
        'emails/host_notification.html',
        booking=booking,
        base_url=current_app.config['APP_BASE_URL'],
    )

    msg = Message(subject=subject, recipients=[host.email], html=html_body)
    try:
        mail.send(msg)
        log_email(booking.id, host.email, subject, 'host_notification', 'sent')
    except Exception as e:
        log_email(booking.id, host.email, subject, 'host_notification', 'failed', str(e))
        raise


def _send_cancellation(booking):
    subject = f'Booking Cancelled — {booking.slot.start_time.strftime("%B %d, %Y")}'
    html_body = render_template(
        'emails/cancellation.html',
        booking=booking,
        base_url=current_app.config['APP_BASE_URL'],
    )
    msg = Message(subject=subject, recipients=[booking.customer_email], html=html_body)
    try:
        mail.send(msg)
        log_email(booking.id, booking.customer_email, subject, 'cancellation', 'sent')
    except Exception as e:
        log_email(booking.id, booking.customer_email, subject, 'cancellation', 'failed', str(e))


def _send_reminder(booking):
    subject = f'Reminder: Your meeting is tomorrow — {booking.slot.start_time.strftime("%B %d, %Y")}'
    html_body = render_template(
        'emails/reminder.html',
        booking=booking,
        base_url=current_app.config['APP_BASE_URL'],
    )
    msg = Message(subject=subject, recipients=[booking.customer_email], html=html_body)
    try:
        mail.send(msg)
        log_email(booking.id, booking.customer_email, subject, 'reminder', 'sent')
    except Exception as e:
        log_email(booking.id, booking.customer_email, subject, 'reminder', 'failed', str(e))


@celery.task
def scan_and_send_reminders():
    """
    Celery Beat task — runs every hour.
    Finds confirmed bookings starting 23–25 hours from now that have not
    yet received a reminder email, and dispatches send_reminder_email_task
    for each one.
    """
    from datetime import timedelta
    from app.models.booking import Booking
    from app.models.slot import Slot

    now = _utcnow()
    window_start = now + timedelta(hours=23)
    window_end = now + timedelta(hours=25)

    # Bookings whose slot falls in the reminder window
    upcoming = (
        Booking.query
        .join(Slot)
        .filter(
            Booking.status == 'confirmed',
            Slot.start_time >= window_start,
            Slot.start_time <= window_end,
        )
        .all()
    )

    for booking in upcoming:
        # Skip if a reminder was already sent
        already_sent = (
            EmailLog.query
            .filter_by(booking_id=booking.id, email_type='reminder', status='sent')
            .first()
        )
        if not already_sent:
            send_reminder_email_task.delay(booking.id)
