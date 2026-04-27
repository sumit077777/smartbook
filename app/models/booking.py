from datetime import datetime, timezone
from app import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Booking(db.Model):
    __tablename__ = 'bookings'

    id = db.Column(db.Integer, primary_key=True)
    slot_id = db.Column(db.Integer, db.ForeignKey('slots.id'), nullable=False)
    host_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    customer_name = db.Column(db.String(120), nullable=False)
    customer_email = db.Column(db.String(255), nullable=False, index=True)
    customer_phone = db.Column(db.String(30))
    notes = db.Column(db.Text)
    status = db.Column(db.String(20), default='confirmed', index=True)  # confirmed, cancelled, rescheduled, completed
    zoom_link = db.Column(db.String(500))
    zoom_meeting_id = db.Column(db.String(100))
    zoom_password = db.Column(db.String(50))
    magic_token = db.Column(db.String(100), unique=True, index=True)
    created_at = db.Column(db.DateTime, default=_utcnow)
    updated_at = db.Column(db.DateTime, default=_utcnow, onupdate=_utcnow)
    cancelled_at = db.Column(db.DateTime)
    cancel_reason = db.Column(db.Text)

    # Relationships
    invoice = db.relationship('Invoice', backref='booking', uselist=False)
    email_logs = db.relationship('EmailLog', backref='booking', lazy='dynamic')
    notifications = db.relationship('Notification', backref='booking', lazy='dynamic',
                                    foreign_keys='Notification.booking_id')

    def generate_magic_token(self):
        import secrets
        self.magic_token = secrets.token_urlsafe(32)

    def __repr__(self):
        return f'<Booking {self.id} {self.customer_email}>'
