from datetime import datetime, timezone
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import (
    StringField, PasswordField, BooleanField, TextAreaField,
    SelectField, IntegerField, DecimalField, DateTimeLocalField,
    DateField, SubmitField
)
from wtforms.validators import (
    DataRequired, Email, Length, EqualTo, Optional,
    NumberRange, ValidationError
)


class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember me')
    submit = SubmitField('Sign In')



class BookingForm(FlaskForm):
    name = StringField('Full Name', validators=[DataRequired(), Length(2, 120)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    phone = StringField('Phone', validators=[Optional(), Length(max=30)])
    notes = TextAreaField('Notes (optional)', validators=[Optional(), Length(max=500)])
    submit = SubmitField('Confirm Booking')


SLOT_DURATIONS = [
    ('15', '15 minutes'),
    ('30', '30 minutes'),
    ('45', '45 minutes'),
    ('60', '1 hour'),
    ('90', '1 hour 30 min'),
    ('120', '2 hours'),
]


class AvailabilityForm(FlaskForm):
    """Host sets a date + availability window; slots are auto-generated from the duration."""
    date = DateField('Date', validators=[DataRequired()])
    window_start = StringField('From', validators=[DataRequired()])   # HH:MM
    window_end = StringField('To', validators=[DataRequired()])       # HH:MM
    slot_duration = SelectField('Slot Duration', choices=SLOT_DURATIONS, validators=[DataRequired()])
    is_recurring = BooleanField('Recurring')
    recurrence_type = SelectField(
        'Repeat',
        choices=[('', '-- Select --'), ('daily', 'Daily'), ('weekly', 'Weekly')],
        validators=[Optional()],
    )
    recurrence_end = DateField('Repeat Until', validators=[Optional()])
    submit = SubmitField('Generate Slots')

    def validate_date(self, field):
        if field.data and field.data < datetime.now(timezone.utc).date():
            raise ValidationError('Date cannot be in the past.')

    def validate_window_end(self, field):
        if self.window_start.data and field.data:
            try:
                sh, sm = (int(x) for x in self.window_start.data.split(':'))
                eh, em = (int(x) for x in field.data.split(':'))
                if (eh * 60 + em) <= (sh * 60 + sm):
                    raise ValidationError('End time must be after start time.')
            except (ValueError, AttributeError):
                raise ValidationError('Enter times in HH:MM format.')


TIMEZONES = [
    ('UTC', 'UTC'),
    ('America/New_York', 'Eastern Time (US)'),
    ('America/Chicago', 'Central Time (US)'),
    ('America/Denver', 'Mountain Time (US)'),
    ('America/Los_Angeles', 'Pacific Time (US)'),
    ('Europe/London', 'London'),
    ('Europe/Paris', 'Paris'),
    ('Europe/Berlin', 'Berlin'),
    ('Asia/Dubai', 'Dubai'),
    ('Asia/Kolkata', 'India'),
    ('Asia/Singapore', 'Singapore'),
    ('Asia/Tokyo', 'Tokyo'),
    ('Australia/Sydney', 'Sydney'),
]


class SettingsForm(FlaskForm):
    name = StringField('Full Name', validators=[DataRequired(), Length(2, 120)])
    timezone = SelectField('Timezone', choices=TIMEZONES)
    bio = TextAreaField('Bio / About', validators=[Optional(), Length(max=1000)])
    service_name = StringField('Service Name', validators=[Optional(), Length(max=120)])
    service_price = DecimalField('Service Price (USD)', validators=[Optional(), NumberRange(min=0)], places=2, default=0)
    service_duration = IntegerField('Session Duration (min)', validators=[Optional(), NumberRange(min=15, max=480)], default=60)
    max_bookings_per_day = IntegerField('Max Bookings / Day', validators=[Optional(), NumberRange(min=1, max=50)], default=8)
    buffer_minutes = IntegerField('Buffer Between Meetings (min)', validators=[Optional(), NumberRange(min=0, max=120)], default=15)
    invoice_prefix = StringField('Invoice Prefix', validators=[Optional(), Length(max=10)], default='INV')
    brand_color = StringField('Brand Color (hex)', validators=[Optional(), Length(min=4, max=7)], default='#3B82F6')
    email_footer = TextAreaField('Email Footer Text', validators=[Optional(), Length(max=500)])
    logo = FileField('Logo', validators=[Optional(), FileAllowed(['jpg', 'jpeg', 'png', 'svg'], 'Images only!')])
    new_password = PasswordField('New Password', validators=[Optional(), Length(min=8, max=128)])
    confirm_password = PasswordField('Confirm Password', validators=[Optional(), EqualTo('new_password')])
    submit = SubmitField('Save Settings')


class HostCreateForm(FlaskForm):
    name = StringField('Full Name', validators=[DataRequired(), Length(2, 120)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    service_name = StringField('Service / Business Name', validators=[Optional(), Length(max=120)])
    temp_password = PasswordField('Temporary Password', validators=[DataRequired(), Length(8, 128)])
    submit = SubmitField('Create Host')


class HostEditForm(FlaskForm):
    name = StringField('Full Name', validators=[DataRequired(), Length(2, 120)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    timezone = SelectField('Timezone', choices=TIMEZONES)
    bio = TextAreaField('Bio / About', validators=[Optional(), Length(max=1000)])
    service_name = StringField('Service Name', validators=[Optional(), Length(max=120)])
    service_price = DecimalField('Service Price (USD)', validators=[Optional(), NumberRange(min=0)], places=2, default=0)
    service_duration = IntegerField('Session Duration (min)', validators=[Optional(), NumberRange(min=15, max=480)], default=60)
    max_bookings_per_day = IntegerField('Max Bookings / Day', validators=[Optional(), NumberRange(min=1, max=50)], default=8)
    buffer_minutes = IntegerField('Buffer Between Meetings (min)', validators=[Optional(), NumberRange(min=0, max=120)], default=15)
    invoice_prefix = StringField('Invoice Prefix', validators=[Optional(), Length(max=10)], default='INV')
    brand_color = StringField('Brand Color (hex)', validators=[Optional(), Length(min=4, max=7)], default='#3B82F6')
    email_footer = TextAreaField('Email Footer Text', validators=[Optional(), Length(max=500)])
    is_active = BooleanField('Account Active')
    submit = SubmitField('Save Changes')


class ChangePasswordForm(FlaskForm):
    new_password = PasswordField('New Password', validators=[DataRequired(), Length(8, 128)])
    confirm = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('new_password')])
    submit = SubmitField('Set Password')


class AdminProfileForm(FlaskForm):
    name = StringField('Full Name', validators=[DataRequired(), Length(2, 120)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    timezone = SelectField('Timezone', choices=TIMEZONES)
    new_password = PasswordField('New Password', validators=[Optional(), Length(min=8, max=128)])
    confirm_password = PasswordField('Confirm Password', validators=[Optional(), EqualTo('new_password')])
    submit = SubmitField('Save Profile')
