from datetime import datetime, timezone
from app import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class EmailLog(db.Model):
    __tablename__ = 'email_logs'

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.id'), nullable=True)
    recipient = db.Column(db.String(255), nullable=False)
    subject = db.Column(db.String(255))
    email_type = db.Column(db.String(50))  # confirmation, reminder, cancellation, invoice
    status = db.Column(db.String(20), default='pending')  # pending, sent, delivered, bounced, failed
    attempts = db.Column(db.Integer, default=0)
    sent_at = db.Column(db.DateTime)
    error_msg = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=_utcnow)

    def __repr__(self):
        return f'<EmailLog {self.recipient} {self.status}>'
