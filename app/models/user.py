from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=True)
    role = db.Column(db.String(20), default='host', nullable=False)  # host, admin
    timezone = db.Column(db.String(50), default='UTC')
    bio = db.Column(db.Text)
    avatar_url = db.Column(db.String(255))
    service_name = db.Column(db.String(120))
    service_price = db.Column(db.Numeric(10, 2), default=0)
    service_duration = db.Column(db.Integer, default=60)  # minutes
    invoice_prefix = db.Column(db.String(20), default='INV')
    max_bookings_per_day = db.Column(db.Integer, default=8)
    buffer_minutes = db.Column(db.Integer, default=15)
    brand_color = db.Column(db.String(7), default='#3B82F6')
    logo_url = db.Column(db.String(255))
    email_footer = db.Column(db.Text)

    # Zoom OAuth — stored encrypted via properties below
    _zoom_access_token = db.Column('zoom_access_token', db.Text)
    _zoom_refresh_token = db.Column('zoom_refresh_token', db.Text)
    zoom_token_expiry = db.Column(db.DateTime)
    zoom_user_id = db.Column(db.String(100))

    is_active = db.Column(db.Boolean, default=True)
    must_change_password = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=_utcnow)
    updated_at = db.Column(db.DateTime, default=_utcnow, onupdate=_utcnow)

    # Relationships — cascade ensures clean host deletion
    slots = db.relationship(
        'Slot', backref='host', lazy='dynamic',
        foreign_keys='Slot.host_id', cascade='all, delete-orphan',
    )
    bookings_as_host = db.relationship(
        'Booking', backref='host', lazy='dynamic',
        foreign_keys='Booking.host_id',
    )
    notifications = db.relationship(
        'Notification', backref='user', lazy='dynamic',
        foreign_keys='Notification.user_id', cascade='all, delete-orphan',
    )

    # ── Encrypted Zoom token properties ──────────────────────────────────────

    @property
    def zoom_access_token(self) -> str | None:
        from app.utils.crypto import decrypt
        return decrypt(self._zoom_access_token)

    @zoom_access_token.setter
    def zoom_access_token(self, value: str | None) -> None:
        from app.utils.crypto import encrypt
        self._zoom_access_token = encrypt(value) if value else value

    @property
    def zoom_refresh_token(self) -> str | None:
        from app.utils.crypto import decrypt
        return decrypt(self._zoom_refresh_token)

    @zoom_refresh_token.setter
    def zoom_refresh_token(self, value: str | None) -> None:
        from app.utils.crypto import encrypt
        self._zoom_refresh_token = encrypt(value) if value else value

    # ── Auth helpers ──────────────────────────────────────────────────────────

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def is_admin(self) -> bool:
        return self.role == 'admin'

    def __repr__(self) -> str:
        return f'<User {self.email}>'
