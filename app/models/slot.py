from datetime import datetime, timezone, timedelta
from app import db


class Slot(db.Model):
    __tablename__ = 'slots'

    id = db.Column(db.Integer, primary_key=True)
    host_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    is_recurring = db.Column(db.Boolean, default=False)
    recurrence_type = db.Column(db.String(20))  # daily, weekly
    recurrence_end = db.Column(db.DateTime)
    status = db.Column(db.String(20), default='available', index=True)  # available, booked, blocked, locked
    locked_until = db.Column(db.DateTime)  # 5-min lock during checkout
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    # Relationships
    bookings = db.relationship('Booking', backref='slot', lazy='dynamic')

    @property
    def duration_minutes(self):
        delta = self.end_time - self.start_time
        return int(delta.total_seconds() / 60)

    def unlock_if_expired(self):
        """Release an expired lock. Call this before checking is_available()."""
        if self.status == 'locked' and self.locked_until:
            if datetime.now(timezone.utc).replace(tzinfo=None) > self.locked_until:
                self.status = 'available'
                self.locked_until = None

    def is_available(self):
        """Check slot availability. Call unlock_if_expired() first if needed."""
        return self.status == 'available'

    def lock(self):
        self.status = 'locked'
        self.locked_until = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5)

    def __repr__(self):
        return f'<Slot {self.id} {self.start_time}>'
